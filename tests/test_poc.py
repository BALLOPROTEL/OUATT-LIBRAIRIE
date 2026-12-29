"""Automated POC tests: independent temp databases, simulated PC1/PC2 HTTP clients."""
import json
import sys
import tempfile
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import poc_server as poc

PASS = "TestSecretPOC_123456"

class PocTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / 'data' / 'test.db'
        self.httpd = poc.PocHTTPServer(('127.0.0.1', 0), self.db, PASS)
        self.port = self.httpd.server_port
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.token = self.login()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(3)
        self.temp.cleanup()

    def call(self, endpoint, data=None, token=None):
        body = json.dumps(data).encode() if data is not None else None
        headers = {'Accept':'application/json'}
        if data is not None: headers['Content-Type'] = 'application/json'
        if token is not None: headers['Authorization'] = f'Bearer {token}'
        req = Request(f'http://127.0.0.1:{self.port}/api/{endpoint}', body, headers,
                      method='POST' if data is not None else 'GET')
        try:
            with urlopen(req, timeout=10) as res:
                return res.status, json.loads(res.read())
        except HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read())

    def login(self):
        status, data = self.call('auth/login', {'username': 'proprietaire', 'password': PASS})
        self.assertEqual(status, 200)
        return data['token']

    def test_health_and_access_protection(self):
        self.assertEqual(self.call('health')[0],200)
        self.assertEqual(self.call('products')[0],401)
        self.assertEqual(self.call('products',token='not-a-token')[0],401)
        status, prod = self.call('products',token=self.token)
        self.assertEqual(status,200)
        self.assertEqual(len(prod['products']),9)
        self.assertEqual(prod['products'][-1]['sku'],'LAST-1')

    def test_persistence_and_sale(self):
        s, r = self.call('sales',{'product_id':1,'quantity':2,'request_id':str(uuid.uuid4())},token=self.token)
        self.assertEqual(s,201)
        self.assertEqual(r['total_fcfa'],1500)
        self.assertEqual(r['stock_now'],18)
        self.assertEqual(poc.get_products(self.db)[0]['stock'],18)
        self.assertEqual(len(poc.get_sales(self.db)),1)
        poc.init_db(self.db)  # Restart/re-open must not reset demo data
        self.assertEqual(poc.get_products(self.db)[0]['stock'],18)
        self.assertEqual(len(poc.get_sales(self.db)),1)

    def test_two_pc_concurrent_last_unit(self):
        first = self.login()  # fake PC 1
        second = self.login() # fake PC 2
        gate = threading.Barrier(2)
        def buy(tok):
            gate.wait(timeout=3)
            return self.call('sales', {'product_id':9,'quantity':1,'request_id':str(uuid.uuid4())}, token=tok)
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(buy,first),pool.submit(buy,second)]
            results = [job.result(timeout=12) for job in jobs]
        self.assertEqual(sorted(x[0] for x in results),[201,409])
        self.assertEqual(poc.get_products(self.db)[-1]['stock'],0)
        self.assertEqual(len(poc.get_sales(self.db)),1)

    def test_idempotency_same_request_no_double_sale(self):
        key = str(uuid.uuid4())
        original = self.call('sales',{'product_id':1,'quantity':3,'request_id':key},token=self.token)
        repeat = self.call('sales',{'product_id':1,'quantity':3,'request_id':key},token=self.token)
        changed = self.call('sales',{'product_id':1,'quantity':4,'request_id':key},token=self.token)
        self.assertEqual(original[0],201)
        self.assertEqual(repeat[0],200)
        self.assertTrue(repeat[1]['replayed'])
        self.assertEqual(changed[0],409)
        self.assertEqual(len(poc.get_sales(self.db)),1)
        self.assertEqual(poc.get_products(self.db)[0]['stock'],17)

    def test_backup_keeps_sales(self):
        self.call('sales',{'product_id':2,'quantity':2,'request_id':str(uuid.uuid4())},token=self.token)
        target = Path(self.temp.name) / 'backup' / 'copy.db'
        poc.backup(self.db,target)
        self.assertTrue(target.exists())
        self.assertEqual(len(poc.get_sales(target)),1)
        self.assertEqual(poc.get_products(target)[1]['stock'],6)
        with self.assertRaises(FileExistsError): poc.backup(self.db,target)

    def test_invalid_quantity_and_security_controls(self):
        self.assertEqual(self.call('sales',{'product_id':1,'quantity':-1,'request_id':str(uuid.uuid4())},token=self.token)[0],400)
        self.assertEqual(self.call('sales',{'product_id':1,'quantity':100,'request_id':str(uuid.uuid4())},token=self.token)[0],409)
        self.assertEqual(self.call('sales',{'product_id':1,'quantity':True,'request_id':str(uuid.uuid4())},token=self.token)[0],400)
        self.assertEqual(len(poc.get_sales(self.db)),0)
        self.assertEqual(poc.get_products(self.db)[0]['stock'],20)
        self.assertEqual(self.call('auth/login',{'username':'proprietaire','password':'bad'})[0],401)

if __name__ == '__main__':
    unittest.main()