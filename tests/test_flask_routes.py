"""Run with: python -m unittest discover -s tests -v. Requires Flask packages."""
import io
import os
import unittest
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import pymupdf

# Set before importing app because Flask-SQLAlchemy reads its configuration on initialization.
TEST_DIR = TemporaryDirectory()
os.environ['CLAIMORA_DATABASE_URL'] = 'sqlite:///' + str(Path(TEST_DIR.name) / 'test.db').replace('\\', '/')
os.environ['CLAIMORA_UPLOAD_DIR'] = str(Path(TEST_DIR.name) / 'uploads')

from app import app, db, User, Warranty  # noqa E402

class ClaimoraRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config['TESTING'] = True
        with app.app_context():
            db.create_all()

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            db.session.remove()
            db.drop_all()
        TEST_DIR.cleanup()

    def setUp(self):
        self.client = app.test_client()
        with app.app_context():
            Warranty.query.delete()
            User.query.delete()
            db.session.commit()

    def csrf_post(self, endpoint, data, **kwargs):
        page = self.client.get(endpoint).get_data(as_text=True)
        match = re.search(r'name="csrf_token" value="([^"]+)"', page)
        self.assertIsNotNone(match, f'CSRF token not found on {endpoint}')
        data = dict(data)
        data['csrf_token'] = match.group(1)
        return self.client.post(endpoint, data=data, **kwargs)

    def create_login(self, email='demo@example.test'):
        signup = self.csrf_post('/signup', data={
            'name':'Demo User', 'email':email, 'password':'testpassword'
        })
        self.assertEqual(signup.status_code, 302)
        login = self.csrf_post('/login',data={'email':email,'password':'testpassword'})
        self.assertEqual(login.status_code,302)

    def test_csrf_rejected_and_login_popup_is_compact(self):
        self.assertEqual(self.client.post('/login', data={'email':'x@y.com','password':'no'}).status_code, 400)
        self.assertIn(b'form session expired', self.client.post('/signup', data={}).data)
        page = self.client.get('/login').get_data(as_text=True)
        self.assertIn('name="csrf_token"', page)
        css = (Path(__file__).parent.parent / 'static' / 'style.css').read_text()
        self.assertIn('flex: 0 0 22px', css)

    def test_account_and_api_authorization(self):
        self.assertEqual(self.client.get('/api/warranty/1').status_code, 401)
        self.create_login()
        self.assertEqual(self.client.get('/api/warranty/1').status_code, 404)
        self.assertEqual(self.client.get('/autofill-demo').status_code, 200)

    def test_about_page_and_navigation(self):
        # About must be reachable by visitors, and all navigation links must be real.
        response = self.client.get('/about')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'How Claimora works', response.data)
        self.assertIn(b'href="/login"', response.data)
        self.assertIn(b'href="/about"', response.data)

        for path in ('/', '/login', '/signup'):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200)
            self.assertIn(b'href="/about"', page.data)

        self.create_login()
        response = self.client.get('/about')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'href="/dashboard"', response.data)
        self.assertIn(b'href="/logout"', response.data)

        for path in ('/dashboard', '/upload', '/review', '/autofill-demo'):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200)
            self.assertIn(b'href="/about"', page.data)

    def test_upload_review_save_and_view_invoice(self):
        self.create_login()
        doc=pymupdf.open(); page=doc.new_page()
        page.insert_text((40,40),'Invoice Number: TEST-123\nPurchase Date: 31/01/2026\nSeller: Example Store\nDemo Headphones',fontsize=12)
        blob=doc.tobytes();doc.close()
        response=self.csrf_post('/upload',data={'invoice':(io.BytesIO(blob),'sample.pdf')},content_type='multipart/form-data')
        self.assertEqual(response.status_code,302)
        self.assertIn('/review',response.location)
        review_page=self.client.get('/review')
        self.assertEqual(review_page.status_code,200)
        save=self.csrf_post('/review',data={
            'manufacturer':'Samsung','product_name':'Demo Headphones','model_number':'XYZ',
            'purchase_date':'2026-01-31','warranty_months':'1','phone':'9876543210',
            'invoice_number':'TEST-123','order_number':'ORDER-123', 'marketplace':'Amazon'
        })
        self.assertEqual(save.status_code,302)
        with app.app_context():
            warranty=Warranty.query.first()
            self.assertEqual(warranty.expiry_date.isoformat(),'2026-02-28')
            warranty_id=warranty.id
        api=self.client.get(f'/api/warranty/{warranty_id}')
        self.assertEqual(api.status_code,200)
        self.assertEqual(api.json['customer_phone'],'9876543210')
        self.assertEqual(api.headers.get('Cache-Control'),'no-store')
        dashboard=self.client.get('/dashboard').get_data(as_text=True)
        self.assertIn('data-claimora-autofill',dashboard)
        self.assertNotIn('9876543210',dashboard)
        invoice=self.client.get(f'/warranty/{warranty_id}/invoice')
        self.assertEqual(invoice.status_code,200)
        self.client.get('/logout')
        self.assertEqual(self.client.get(f'/warranty/{warranty_id}/invoice').status_code,302)
        self.create_login(email='other@example.test')
        self.assertEqual(self.client.get(f'/api/warranty/{warranty_id}').status_code,404)
        self.assertEqual(self.client.get(f'/warranty/{warranty_id}/invoice').status_code,404)

if __name__=='__main__':
    unittest.main()
