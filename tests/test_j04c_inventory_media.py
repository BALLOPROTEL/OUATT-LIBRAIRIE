"""Photos and physical inventory on isolated demo database."""
from contextlib import closing
from pathlib import Path
import base64,sqlite3,struct,tempfile,unittest,uuid,zlib
import test_poc as previous
import poc_server as mod
from catalog_media import SIGNATURE,chunk,normalize_png
from ops.backup_cli import snapshot,restore_copy

def sample_png():
    return SIGNATURE+chunk(b"IHDR",struct.pack(">IIBBBBB",1,1,8,2,0,0,0))+chunk(b"tEXt",b"Comment\x00metadata")+chunk(b"IDAT",zlib.compress(b"\x00\x14\x32\x50"))+chunk(b"IEND",b"")

class Integration(unittest.TestCase):
    setUp=previous.PocTests.setUp
    tearDown=previous.PocTests.tearDown
    call=previous.PocTests.call
    login=previous.PocTests.login
    def photo(self, png, revision=0, token=None):
        return self.call("catalog/products/1/photo",{"png":png,"expected_revision":revision},token=token or self.token)
    def count(self,counted,revision=0,key=None,token=None):
        return self.call("catalog/products/1/inventory",{"counted":counted,"expected_revision":revision,"reason":"Comptage physique","request_id":key or str(uuid.uuid4())},token=token or self.token)

    def test_photo_normalized_replaced_and_removed(self):
        png=base64.b64encode(sample_png()).decode()
        self.assertEqual(self.photo(png)[0],200)
        code,record=self.call("catalog/products/1/photo",token=self.token)
        self.assertEqual(code,200)
        self.assertNotIn(b"metadata",base64.b64decode(record["png"]))
        self.assertEqual(record["revision"],1)
        self.assertEqual(mod.get_products(self.db)[0]["has_photo"],1)
        self.assertEqual(self.photo(None,0)[0],409)
        self.assertEqual(self.photo(None,1)[0],200)
        self.assertIsNone(self.call("catalog/products/1/photo",token=self.token)[1]["png"])

    def test_bad_image_rejected(self):
        for raw in (b"<svg/>",sample_png()+b"junk",sample_png()[:-1],sample_png().replace(b"metadata",b"modified")):
            self.assertEqual(self.photo(base64.b64encode(raw).decode())[0],400)
        large=SIGNATURE+chunk(b"IHDR",struct.pack(">IIBBBBB",385,1,8,2,0,0,0))+chunk(b"IDAT",b"x")+chunk(b"IEND",b"")
        self.assertEqual(self.photo(base64.b64encode(large).decode())[0],400)
        self.assertEqual(mod.get_products(self.db)[0]["has_photo"],0)

    def test_count_delta_idempotence_and_no_discrepancy(self):
        key=str(uuid.uuid4())
        code,result=self.count(17,key=key)
        self.assertEqual((code,result["delta"],result["stock_after"]),(201,-3,17))
        self.assertEqual(self.count(17,key=key)[0],200)
        self.assertEqual(self.count(18,key=key)[0],409)
        self.assertEqual(self.count(17,1)[0],201)
        rows=self.call("inventory",token=self.token)[1]["counts"]
        self.assertEqual([(r["delta"],r["counted"]) for r in rows],[(0,17),(-3,17)])
        self.assertEqual(len(mod.list_stock_adjustments(self.db)),1)

    def test_sale_and_manual_adjustment_invalidate_count_even_if_net_unchanged(self):
        self.assertEqual(self.call("sales",{"product_id":1,"quantity":1,"request_id":str(uuid.uuid4())},token=self.token)[0],201)
        self.assertEqual(self.call("catalog/products/1/adjust-stock",{"delta":1,"reason":"Retour fictif","request_id":str(uuid.uuid4())},token=self.token)[0],201)
        self.assertEqual(self.count(19,0)[0],409)
        self.assertEqual(self.count(19,2)[0],201)
        self.assertEqual(mod.get_products(self.db)[0]["stock"],19)

    def test_permissions_and_no_cost_leak(self):
        for role in ("caissier","stock"):
            username="media_"+role
            self.assertEqual(self.call("users",{"username":username,"display_name":"Compte test","role":role,"password":"TestUserPassword123"},token=self.token)[0],201)
            _,session=self.call("auth/login",{"username":username,"password":"TestUserPassword123"})
            tok=session["token"]
            self.assertEqual(self.photo(None,token=tok)[0],403)
            self.assertEqual(self.call("catalog/products/1/photo",token=tok)[0],200)
            self.assertNotIn("cost_fcfa",self.call("products",token=tok)[1]["products"][0])
            self.assertEqual(self.call("inventory",token=tok)[0],200 if role=="stock" else 403)
            if role=="caissier":self.assertEqual(self.count(17,token=tok)[0],403)
        self.assertEqual(self.call("catalog/products/1/photo")[0],401)

    def test_backup_restore_preserves_photos_and_counts(self):
        self.assertEqual(self.photo(base64.b64encode(sample_png()).decode())[0],200)
        self.assertEqual(self.count(17)[0],201)
        archive,_=snapshot(self.db,Path(self.temp.name)/"archive")
        out=Path(self.temp.name)/"restore.db";restore_copy(archive,out)
        self.assertEqual(mod.product_photo(out,1),mod.product_photo(self.db,1))
        self.assertEqual(mod.list_inventory(out),mod.list_inventory(self.db))
        self.assertEqual(mod.get_products(out)[0]["stock"],17)

class Migration(unittest.TestCase):
    def test_v5_copy_preserves_price_history_and_sales(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"copy.db";mod.init_db(db);mod.initial_owner(db,"TestOwnerPassword123")
            self.assertEqual(mod.sell(db,1,16,str(uuid.uuid4()))[0],201)
            self.assertEqual(mod.change_prices(db,1,{"price_fcfa":900,"cost_fcfa":450,"expected_revision":0,"reason":"Révision fournisseur"},1)[0],200)
            with closing(sqlite3.connect(db)) as c,c:
                c.execute("DROP TABLE inventory_counts")
                for col in ("stock_revision","photo_png","photo_revision"):
                    c.execute("ALTER TABLE products DROP COLUMN "+col)
                c.execute("PRAGMA user_version=5")
            mod.init_db(db);mod.init_db(db)
            p=mod.get_products(db)[0]
            self.assertEqual((p["stock"],p["price_fcfa"],p["price_revision"],p["has_photo"]),(4,900,1,0))
            self.assertEqual(mod.get_sales(db)[0]["total_fcfa"],12000)
            self.assertEqual(len(mod.read_prices(db,1)[1]["history"]),2)
            saves=list(Path(tmp).glob("*.avant_J04C_*.db"));self.assertEqual(len(saves),1)
            with closing(sqlite3.connect(saves[0])) as c:
                self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],5)

if __name__=="__main__":unittest.main()
