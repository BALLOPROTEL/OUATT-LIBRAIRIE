"""J03-A integration and legacy migration tests, all data fictional."""
from __future__ import annotations

import sqlite3
from contextlib import closing
import tempfile
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import poc_server as mod
import test_poc as previous


class CatalogApiTests(unittest.TestCase):
    setUp = previous.PocTests.setUp
    tearDown = previous.PocTests.tearDown
    call = previous.PocTests.call
    login = previous.PocTests.login
    """Inherit HTTP fixture for independent test DB, no production data."""
    def test_create_product_and_stock_adjustment(self):
        data={'sku':'TEST-NEW-01','name':'Cahier de démonstration','category':'Fournitures scolaires','unit':'unité',
              'price_fcfa':1200,'cost_fcfa':850,'stock':9,'warning_stock':2}
        status,item=self.call('catalog/products',data,token=self.token)
        self.assertEqual(status,201)
        prod_id=item['id']
        self.assertEqual(self.call('catalog/products',data,token=self.token)[0],409)
        status,rows=self.call('products',token=self.token)
        p=next(x for x in rows['products'] if x['id']==prod_id)
        self.assertEqual(p['cost_fcfa'],850)
        self.assertEqual(p['stock'],9)
        self.assertEqual(p['unit'],'unité')
        req=str(uuid.uuid4())
        code,adj=self.call(f'catalog/products/{prod_id}/adjust-stock',{'delta':-3,'reason':'Inventaire de démonstration','request_id':req},token=self.token)
        self.assertEqual((code,adj['stock_after']),(201,6))
        code,r=self.call(f'catalog/products/{prod_id}/adjust-stock',{'delta':-3,'reason':'Inventaire de démonstration','request_id':req},token=self.token)
        self.assertEqual(code,200)
        self.assertTrue(r['replayed'])
        self.assertEqual(self.call(f'catalog/products/{prod_id}/adjust-stock',{'delta':-2,'reason':'Inventaire de démonstration','request_id':req},token=self.token)[0],409)
        hist=self.call('stock-adjustments',token=self.token)[1]['adjustments']
        self.assertEqual(len([x for x in hist if x['sku']=='TEST-NEW-01']),2) # initial + manual
        self.assertEqual(mod.get_products(self.db)[-1]['stock'],6)

    def test_invalid_product_and_negative_stock(self):
        token=self.token
        values={'sku':'BAD!','name':'a','category':'X','price_fcfa':True,'stock':-1}
        self.assertEqual(self.call('catalog/products',values,token=token)[0],400)
        self.assertEqual(self.call('catalog/products',{'sku':'BAD!'},token=token)[0],400)
        for delta,reason in [(-21,'Inventaire local'),(0,'Inventaire local'),(-1,'no')]:
            c,_=self.call('catalog/products/1/adjust-stock',{'delta':delta,'reason':reason,'request_id':str(uuid.uuid4())},token=token)
            self.assertIn(c,(400,409))
        self.assertEqual(mod.get_products(self.db)[0]['stock'],20)

    def test_unauthenticated_write_denied(self):
        p={'sku':'SEC-TEST','name':'Test sécurité','category':'Papeterie','price_fcfa':100,'stock':1}
        self.assertEqual(self.call('catalog/products',p)[0],401)
        self.assertEqual(self.call('catalog/products/1/adjust-stock',{'delta':1,'reason':'test entrée','request_id':str(uuid.uuid4())})[0],401)
        self.assertEqual(self.call('stock-adjustments')[0],401)

    def test_concurrent_stock_correction_never_negative(self):
        # Two independent HTTP sessions race to remove the same last unit.
        stamp=str(uuid.uuid4())[:8].upper()
        _,created=self.call('catalog/products',{'sku':'RACE-'+stamp,'name':'Dernière unité test','category':'Démo','price_fcfa':100,'stock':1},token=self.token)
        pid=created['id']
        other=self.login()
        barrier=threading.Barrier(2)
        def take(tok):
            barrier.wait(timeout=5)
            return self.call(f'catalog/products/{pid}/adjust-stock',{'delta':-1,'reason':'Contrôle concurrence','request_id':str(uuid.uuid4())},token=tok)
        with ThreadPoolExecutor(max_workers=2) as pool:
            fs=[pool.submit(take,t) for t in (other,self.token)]
            results=[f.result(timeout=10)[0] for f in fs]
        self.assertEqual(sorted(results),[201,409])
        self.assertEqual(next(p for p in mod.get_products(self.db) if p['id']==pid)['stock'],0)

    def test_static_frontend_routes(self):
        from urllib.request import urlopen
        base=f'http://127.0.0.1:{self.port}'
        with urlopen(base+'/',timeout=5) as response:
            html=response.read().decode('utf-8')
        self.assertIn('view-catalogue',html)
        self.assertIn('view-stock',html)
        with urlopen(base+'/app.js',timeout=5) as response:
            js=response.read().decode('utf-8')
        self.assertIn('catalog/products',js)


class MigrationTests(unittest.TestCase):
    def test_migration_from_v1_preserves_records_and_writes_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'old.db'
            with closing(sqlite3.connect(db)) as c, c:
                c.execute('CREATE TABLE products(id INTEGER PRIMARY KEY,sku TEXT UNIQUE,name TEXT,category TEXT,price_fcfa INTEGER,stock INTEGER,warning_stock INTEGER)')
                c.execute('CREATE TABLE sales(id INTEGER PRIMARY KEY,request_id TEXT UNIQUE,product_id INTEGER,quantity INTEGER,price_fcfa INTEGER,total_fcfa INTEGER,created_at TEXT)')
                c.execute('CREATE TABLE stock_movements(id INTEGER PRIMARY KEY,sale_id INTEGER,product_id INTEGER,delta INTEGER,created_at TEXT)')
                c.execute("INSERT INTO products VALUES (1,'OLD-A','Cahier historique','Papeterie',500,10,2)")
                c.execute("INSERT INTO sales VALUES (1,'legacy_12345678',1,2,500,1000,'2026-01-01')")
                c.execute('PRAGMA user_version=1')
            mod.init_db(db)
            with closing(sqlite3.connect(db)) as c, c:
                self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],6)
                self.assertEqual(c.execute('SELECT COUNT(*) FROM sales').fetchone()[0],1)
                self.assertEqual(c.execute('SELECT stock FROM products WHERE sku="OLD-A"').fetchone()[0],10)
                self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            copies=list(Path(tmp).glob('old.avant_J03_*.db'))
            self.assertEqual(len(copies),1)
            with closing(sqlite3.connect(copies[0])) as backup, backup:
                self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0],1)
                self.assertEqual(backup.execute('SELECT COUNT(*) FROM sales').fetchone()[0],1)


if __name__=='__main__':unittest.main()