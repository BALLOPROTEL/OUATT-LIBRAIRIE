"""J04-A: optional barcode, variant, stock independence and safe v3 migration."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
import uuid

import test_poc as previous
import poc_server as mod

class CatalogTests(unittest.TestCase):
    setUp = previous.PocTests.setUp
    tearDown = previous.PocTests.tearDown
    call = previous.PocTests.call
    login = previous.PocTests.login

    def create(self, sku, **kwargs):
        data = {"sku":sku, "name":"Cahier de test", "category":"Papeterie", "price_fcfa":500, "stock":5}
        data.update(kwargs)
        return self.call("catalog/products", data, token=self.token)

    def test_variant_and_unit_independent_stock(self):
        a, blue = self.create("CAH-BLEU", variant="Bleu", barcode="001234", unit="paquet")
        b, red = self.create("CAH-ROUGE", variant="Rouge", barcode="001235", unit="unité")
        self.assertEqual((a,b),(201,201))
        status, _ = self.call("sales", {"product_id":blue["id"], "quantity":2, "request_id":str(uuid.uuid4())}, token=self.token)
        self.assertEqual(status,201)
        products = {p["sku"]:p for p in self.call("products",token=self.token)[1]["products"]}
        self.assertEqual((products["CAH-BLEU"]["barcode"],products["CAH-BLEU"]["variant"],products["CAH-BLEU"]["unit"],products["CAH-BLEU"]["stock"]),("001234","Bleu","paquet",3))
        self.assertEqual(products["CAH-ROUGE"]["stock"],5)

    def test_barcode_duplicate_and_optional(self):
        self.assertEqual(self.create("CODE-A",barcode="ab001")[0],201)
        self.assertEqual(self.create("CODE-B",barcode="AB001")[0],409)
        self.assertEqual(self.create("CODE-C",barcode="")[0],201)
        self.assertEqual(self.create("CODE-D")[0],201)
        self.assertEqual(self.create("CODE-A",barcode="AB002")[0],409)

    def test_invalid_barcode_variant_unit(self):
        for bad in (123, None, "A B", "a"*65):
            self.assertEqual(self.create("BAD-CODE",barcode=bad)[0],400)
        for bad in (None, "x"*81, "ligne\n2"):
            self.assertEqual(self.create("BAD-VAR",variant=bad)[0],400)
        self.assertEqual(self.create("BAD-UNIT",unit="carton")[0],400)

    def test_cashier_cannot_create_catalog_record(self):
        code,_=self.call('users',{'username':'caissier04','display_name':'Caissier de test','role':'caissier','password':'StrongCashierPass123'},token=self.token)
        self.assertEqual(code,201)
        _,session=self.call('auth/login',{'username':'caissier04','password':'StrongCashierPass123'})
        self.assertEqual(self.call('catalog/products',{'sku':'DENIED-04','name':'Test interdit','category':'Papeterie','barcode':'123'},token=session['token'])[0],403)
        items=self.call('products',token=session['token'])[1]['products']
        self.assertNotIn('cost_fcfa',items[0])

class MigrationTests(unittest.TestCase):
    def test_v3_copy_preserves_sale_stock_and_accounts(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"copie_j03_test.db"
            mod.init_db(db)
            mod.initial_owner(db,"TestOwnerPassword123")
            self.assertEqual(mod.sell(db,1,16,str(uuid.uuid4()))[0],201)
            with closing(sqlite3.connect(db)) as c, c:
                c.execute("DROP TABLE inventory_counts")
                c.execute("ALTER TABLE products DROP COLUMN stock_revision")
                c.execute("ALTER TABLE products DROP COLUMN photo_png")
                c.execute("ALTER TABLE products DROP COLUMN photo_revision")
                c.execute("DROP TABLE price_changes")
                c.execute("ALTER TABLE products DROP COLUMN price_revision")
                c.execute("DROP INDEX products_barcode_unique")
                c.execute("ALTER TABLE products DROP COLUMN barcode")
                c.execute("ALTER TABLE products DROP COLUMN variant")
                c.execute("PRAGMA user_version=3")
            mod.init_db(db)
            mod.init_db(db)
            with closing(sqlite3.connect(db)) as c:
                self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],6)
                self.assertEqual(c.execute("SELECT stock,barcode,variant FROM products WHERE sku='CAH-100'").fetchone(),(4,None,""))
                self.assertEqual(c.execute("SELECT quantity,total_fcfa FROM sales WHERE id=1").fetchone(),(16,12000))
                self.assertEqual(c.execute("SELECT COUNT(*) FROM users").fetchone()[0],1)
                self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            snapshots=list(Path(tmp).glob("*.avant_J04A_*.db"))
            self.assertEqual(len(snapshots),1)
            with closing(sqlite3.connect(snapshots[0])) as c:
                self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],3)
                self.assertEqual(c.execute("SELECT stock FROM products WHERE sku='CAH-100'").fetchone()[0],4)

if __name__=="__main__":
    unittest.main()
