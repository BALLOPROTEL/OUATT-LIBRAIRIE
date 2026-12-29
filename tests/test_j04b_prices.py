"""J04-B: history, immutable receipts, role boundaries and stale edits."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

import test_poc as previous
import poc_server as mod
from ops.backup_cli import snapshot, restore_copy

class PriceTests(unittest.TestCase):
    setUp=previous.PocTests.setUp
    tearDown=previous.PocTests.tearDown
    call=previous.PocTests.call
    login=previous.PocTests.login
    def change(self,**change):
        payload={'price_fcfa':900,'cost_fcfa':400,'expected_revision':0,'reason':'Révision fournisseur'}
        payload.update(change)
        return self.call('catalog/products/1/prices',payload,token=self.token)

    def test_price_history_and_sales_immutable(self):
        key=str(uuid.uuid4())
        code,old=self.call('sales',{'product_id':1,'quantity':2,'request_id':key,'expected_price_fcfa':750},token=self.token)
        self.assertEqual((code,old['total_fcfa']),(201,1500))
        self.assertEqual(self.change()[0],200)
        code,info=self.call('catalog/products/1/prices',token=self.token)
        self.assertEqual(code,200)
        self.assertEqual(info['product']['price_revision'],1)
        self.assertEqual(len(info['history']),2)
        h=info['history'][0]
        self.assertEqual((h['old_price_fcfa'],h['new_price_fcfa'],h['old_cost_fcfa'],h['new_cost_fcfa'],h['username']),(750,900,0,400,'proprietaire'))
        self.assertEqual(info['history'][1]['revision'],0)
        code,replay=self.call('sales',{'product_id':1,'quantity':2,'request_id':key,'expected_price_fcfa':750},token=self.token)
        self.assertEqual((code,replay['total_fcfa']),(200,1500))
        self.assertEqual(self.call('sales',{'product_id':1,'quantity':1,'request_id':str(uuid.uuid4()),'expected_price_fcfa':750},token=self.token)[0],409)
        self.assertEqual(mod.get_products(self.db)[0]['stock'],18)
        code,new=self.call('sales',{'product_id':1,'quantity':1,'request_id':str(uuid.uuid4()),'expected_price_fcfa':900},token=self.token)
        self.assertEqual((code,new['total_fcfa']),(201,900))
        self.assertEqual([(x['price_fcfa'],x['total_fcfa']) for x in mod.get_sales(self.db)],[(900,900),(750,1500)])

    def test_roles_no_price_history_leak(self):
        for role in ('administrateur','caissier','stock'):
            username='test_'+role
            self.assertEqual(self.call('users',{'username':username,'display_name':'Compte test','role':role,'password':'TestRolePassword123'},token=self.token)[0],201)
            _,session=self.call('auth/login',{'username':username,'password':'TestRolePassword123'})
            tok=session['token']
            self.assertEqual(self.call('catalog/products/1/prices',token=tok)[0],403)
            self.assertEqual(self.call('catalog/products/1/prices',{'price_fcfa':900,'cost_fcfa':750,'expected_revision':0,'reason':'Révision fournisseur'},token=tok)[0],403)
            self.assertNotIn('cost_fcfa',self.call('products',token=tok)[1]['products'][0])
        self.assertEqual(self.call('catalog/products/1/prices')[0],401)

    def test_validation_and_no_history_for_noop(self):
        for data in ({'price_fcfa':True},{'cost_fcfa':-1},{'price_fcfa':100000001},{'reason':'abc'},{'expected_revision':False},{'price_fcfa':750,'cost_fcfa':0}):
            self.assertEqual(self.change(**data)[0],400)
        self.assertEqual(self.change(expected_revision=99)[0],409)
        self.assertEqual(len(self.call('catalog/products/1/prices',token=self.token)[1]['history']),1)
        self.assertEqual(self.call('catalog/products/9999/prices',token=self.token)[0],404)
        self.assertEqual(self.call('catalog/products/9999/prices',{'price_fcfa':900,'cost_fcfa':400,'expected_revision':0,'reason':'Test produit absent'},token=self.token)[0],404)

    def test_two_concurrent_edits_only_one_wins(self):
        barrier=threading.Barrier(2)
        def edit(price):
            barrier.wait(timeout=5)
            return self.change(price_fcfa=price)[0]
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs=[pool.submit(edit,p) for p in (900,1000)]
            self.assertEqual(sorted(j.result(timeout=12) for j in jobs),[200,409])
        self.assertEqual(len(self.call('catalog/products/1/prices',token=self.token)[1]['history']),2)

    def test_backup_restore_preserves_price_history(self):
        self.assertEqual(self.change()[0],200)
        archive,_=snapshot(self.db,Path(self.temp.name)/"backups")
        restored=Path(self.temp.name)/"restored.db"
        restore_copy(archive,restored)
        code,prices=mod.read_prices(restored,1)
        self.assertEqual(code,200)
        self.assertEqual(prices["product"]["price_fcfa"],900)
        self.assertEqual([(h["revision"],h["new_price_fcfa"]) for h in prices["history"]],[(1,900),(0,750)])

    def test_creation_baseline(self):
        code,p=self.call('catalog/products',{'sku':'TEST-PRIX','name':'Article test','category':'Papeterie','price_fcfa':1200,'cost_fcfa':700},token=self.token)
        self.assertEqual(code,201)
        code,h=self.call(f"catalog/products/{p['id']}/prices",token=self.token)
        self.assertEqual(code,200)
        self.assertEqual((h['history'][0]['revision'],h['history'][0]['old_price_fcfa'],h['history'][0]['new_price_fcfa'],h['history'][0]['new_cost_fcfa']),(0,None,1200,700))

class MigrationTests(unittest.TestCase):
    def test_v4_copy_preserves_existing_data_and_creates_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'copy.db'
            mod.init_db(db)
            mod.initial_owner(db,'TestOwnerPassword123')
            self.assertEqual(mod.sell(db,1,16,str(uuid.uuid4()))[0],201)
            with closing(sqlite3.connect(db)) as c,c:
                c.execute("UPDATE products SET barcode='00123',variant='Bleu' WHERE id=1")
                c.execute('DROP TABLE inventory_counts')
                c.execute('ALTER TABLE products DROP COLUMN stock_revision')
                c.execute('ALTER TABLE products DROP COLUMN photo_png')
                c.execute('ALTER TABLE products DROP COLUMN photo_revision')
                c.execute('DROP TABLE price_changes')
                c.execute('ALTER TABLE products DROP COLUMN price_revision')
                c.execute('PRAGMA user_version=4')
            mod.init_db(db);mod.init_db(db)
            with closing(sqlite3.connect(db)) as c:
                self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],6)
                self.assertEqual(c.execute('SELECT stock,barcode,variant FROM products WHERE id=1').fetchone(),(4,'00123','Bleu'))
                self.assertEqual(c.execute('SELECT quantity,total_fcfa FROM sales WHERE id=1').fetchone(),(16,12000))
                self.assertEqual(c.execute('SELECT COUNT(*) FROM users').fetchone()[0],1)
                self.assertEqual(c.execute('SELECT revision,old_price_fcfa,new_price_fcfa FROM price_changes WHERE product_id=1').fetchone(),(0,None,750))
            snapshots=list(Path(tmp).glob('*.avant_J04B_*.db'))
            self.assertEqual(len(snapshots),1)
            with closing(sqlite3.connect(snapshots[0])) as c:
                self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],4)
                self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')

if __name__=='__main__':unittest.main()
