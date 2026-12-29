"""J03-B — checks authorizations on HTTP API; only independent fictional DBs."""
from __future__ import annotations

import sqlite3
from contextlib import closing
import tempfile
import unittest
import uuid
from pathlib import Path

import poc_server as mod
from test_poc import PocTests, PASS


class UsersPermissionsTests(PocTests):
    """HTTP fixture has a freshly bootstrapped owner account."""
    def user(self, username, role, password='UserSecretPass_123456'):
        code, result = self.call('users', {'username': username, 'display_name':username.title(),
                                          'role':role, 'password':password},token=self.token)
        self.assertEqual(code,201,result)
        code, login=self.call('auth/login', {'username':username,'password':password})
        self.assertEqual(code,200)
        return result['id'],login['token']

    def test_owner_me_and_old_shared_login_gone(self):
        status, me = self.call('me', token=self.token)
        self.assertEqual(status, 200)
        self.assertEqual(me['role'],'proprietaire')
        self.assertIn('finance:read',me['permissions'])
        self.assertEqual(self.call('login', {'password':PASS})[0],410)
        self.assertEqual(self.call('users',token=self.token)[0],200)
        self.assertEqual(self.call('audit',token=self.token)[0],200)

    def test_role_matrix_and_no_data_leaks(self):
        _,cashier=self.user('vendeur01','caissier')
        _,stock=self.user('magasin01','stock')
        _,admin=self.user('admin01','administrateur')
        for tok in (cashier,stock,admin):
            c,p=self.call('products',token=tok)
            self.assertEqual(c,200)
            self.assertNotIn('cost_fcfa',p['products'][0])
            self.assertEqual(self.call('stats',token=tok)[0],403)
            self.assertEqual(self.call('sales',token=tok)[0],403)
            self.assertEqual(self.call('audit',token=tok)[0],403)
        self.assertEqual(self.call('sales',{'product_id':1,'quantity':1,'request_id':str(uuid.uuid4())},token=cashier)[0],201)
        self.assertEqual(self.call('catalog/products/1/adjust-stock',{'delta':1,'reason':'Correction stock','request_id':str(uuid.uuid4())},token=cashier)[0],403)
        self.assertEqual(self.call('catalog/products',{'sku':'DENIED-01','name':'Produit interdit','category':'Papeterie'},token=cashier)[0],403)
        self.assertEqual(self.call('users',token=cashier)[0],403)
        self.assertEqual(self.call('sales',{'product_id':1,'quantity':1,'request_id':str(uuid.uuid4())},token=stock)[0],403)
        self.assertEqual(self.call('catalog/products/1/adjust-stock',{'delta':1,'reason':'Correction stock','request_id':str(uuid.uuid4())},token=stock)[0],201)
        self.assertEqual(self.call('stock-adjustments',token=stock)[0],200)
        self.assertEqual(self.call('catalog/products',{'sku':'ST-01','name':'Interdit au stock','category':'Papeterie'},token=stock)[0],403)
        self.assertEqual(self.call('catalog/products',{'sku':'AD-01','name':'Autorisé admin','category':'Papeterie'},token=admin)[0],201)
        self.assertEqual(self.call('users',token=admin)[0],200)

    def test_admin_cannot_promote_to_admin_or_touch_owner(self):
        _,admin=self.user('admin02','administrateur')
        c,_=self.call('users',{'username':'sousadmin','display_name':'Sous admin','role':'administrateur','password':'StrongUserPass_3435'},token=admin)
        self.assertEqual(c,403)
        c,_=self.call('users',{'username':'autreowner','display_name':'Autre owner','role':'proprietaire','password':'StrongUserPass_3435'},token=admin)
        self.assertEqual(c,403)
        self.assertEqual(self.call('users/1/deactivate',{},token=admin)[0],403)
        self.assertEqual(self.call('users/1/reset-password',{'password':'StrongUserPass_3435'},token=admin)[0],403)
        self.assertEqual(self.call('users/2/deactivate',{},token=admin)[0],403)
        self.assertEqual(self.call('users/2/deactivate',{},token=self.token)[0],200)

    def test_password_reset_revokes_existing_token(self):
        uid,tok=self.user('vendeur02','caissier')
        self.assertEqual(self.call('me',token=tok)[0],200)
        c,r=self.call(f'users/{uid}/reset-password',{'password':'NouveauSecret_12345'},token=self.token)
        self.assertEqual(c,200,r)
        self.assertEqual(self.call('me',token=tok)[0],401)
        self.assertEqual(self.call('auth/login',{'username':'vendeur02','password':'UserSecretPass_123456'})[0],401)
        code,new=self.call('auth/login',{'username':'vendeur02','password':'NouveauSecret_12345'})
        self.assertEqual(code,200)
        self.assertEqual(self.call('me',token=new['token'])[0],200)

    def test_deactivation_kicks_user_and_blocks_new_login(self):
        uid,tok=self.user('vendeur03','caissier')
        self.assertEqual(self.call(f'users/{uid}/deactivate',{},token=self.token)[0],200)
        self.assertEqual(self.call('me',token=tok)[0],401)
        self.assertEqual(self.call('auth/login',{'username':'vendeur03','password':'UserSecretPass_123456'})[0],401)

    def test_weak_password_and_username_rejected_and_hash_is_not_plaintext(self):
        p={'username':'weakuser','display_name':'Weak Name','role':'caissier','password':'too_short'}
        self.assertEqual(self.call('users',p,token=self.token)[0],400)
        p.update(password='LongGoodSecret123!')
        self.assertEqual(self.call('users',p,token=self.token)[0],201)
        with closing(sqlite3.connect(self.db)) as c, c:
            digest=c.execute("SELECT password_hash FROM users WHERE username='weakuser'").fetchone()[0]
            self.assertNotIn('LongGoodSecret123!',digest)
            self.assertTrue(digest.startswith('pbkdf2_sha256$600000$'))

    def test_five_failed_logins_are_rate_limited(self):
        for n in range(5):
            self.assertEqual(self.call('auth/login',{'username':'proprietaire','password':'incorrect'})[0],401)
        self.assertEqual(self.call('auth/login',{'username':'proprietaire','password':PASS})[0],429)

    def test_audit_shows_actor_without_password(self):
        self.user('vendeur04','caissier')
        c,r=self.call('sales',{'product_id':1,'quantity':1,'request_id':str(uuid.uuid4())},token=self.token)
        self.assertEqual(c,201,r)
        self.assertEqual(self.call('catalog/products/1/adjust-stock',{'delta':1,'reason':'Entrée test audit','request_id':str(uuid.uuid4())},token=self.token)[0],201)
        rows=self.call('audit',token=self.token)[1]['audit']
        self.assertIn('user.created',[x['action'] for x in rows])
        self.assertIn('sale.created',[x['action'] for x in rows])
        self.assertIn('stock.adjusted',[x['action'] for x in rows])
        self.assertNotIn('UserSecretPass_123456',str(rows))

    def test_no_owner_deletion_and_no_duplicate_username(self):
        self.assertEqual(self.call('users/1/deactivate',{},token=self.token)[0],403)
        uid,_=self.user('vendeur05','caissier')
        self.assertEqual(self.call('users',{'username':'vendeur05','display_name':'Dup','role':'caissier','password':'NewPassword_12345'},token=self.token)[0],409)
        self.assertEqual(len([x for x in mod.list_users(self.db) if x['username']=='vendeur05']),1)


class MigrationV3Tests(unittest.TestCase):
    def test_existing_v2_migrates_with_backup_and_preserves_sales(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'oldv2.db'
            mod.init_db(db)
            with closing(sqlite3.connect(db)) as c, c:
                c.execute('DROP TABLE inventory_counts')
                c.execute('ALTER TABLE products DROP COLUMN stock_revision')
                c.execute('ALTER TABLE products DROP COLUMN photo_png')
                c.execute('ALTER TABLE products DROP COLUMN photo_revision')
                c.execute('DROP TABLE price_changes')
                c.execute('ALTER TABLE products DROP COLUMN price_revision')
                c.execute('DROP INDEX products_barcode_unique')
                c.execute('ALTER TABLE products DROP COLUMN barcode')
                c.execute('ALTER TABLE products DROP COLUMN variant')
                c.execute('DROP TABLE users')
                c.execute('DROP TABLE audit_events')
                c.execute('PRAGMA user_version=2')
            mod.init_db(db)
            with closing(sqlite3.connect(db)) as c, c:
                self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],6)
                self.assertEqual(c.execute('SELECT COUNT(*) FROM products').fetchone()[0],9)
                self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            previous=list(Path(tmp).glob('oldv2.avant_J03B_*.db'))
            self.assertEqual(len(previous),1)
            with closing(sqlite3.connect(previous[0])) as c, c:self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],2)

    def test_password_recovery_offline_then_login(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'recover.db'
            mod.init_db(db)
            self.assertTrue(mod.initial_owner(db,'RecoveryBegin_12345'))
            self.assertFalse(mod.initial_owner(db,'ShouldNotOverwrite_12345'))
            mod.reset_owner_password(db,'NewRecoveryPass_12345')
            with closing(sqlite3.connect(db)) as c, c:
                value=c.execute("SELECT password_hash FROM users WHERE username='proprietaire'").fetchone()[0]
                self.assertTrue(mod.verify_password('NewRecoveryPass_12345',value))
                self.assertFalse(mod.verify_password('RecoveryBegin_12345',value))

if __name__=='__main__':unittest.main()