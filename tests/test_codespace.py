import unittest
from flask import Flask,request
from codespace_guard import CodespaceGuard

class GuardTests(unittest.TestCase):
    def setUp(self):
        self.guard=CodespaceGuard('my-test','app.github.dev','workspace_data')
        a=Flask(__name__)
        @a.before_request
        def protect(): return self.guard.protect('csrf')
        @a.route('/login',methods=['GET','POST'])
        @a.route('/studio')
        @a.route('/api/session')
        @a.route('/api/action',methods=['POST'])
        def ok(): return 'ok'
        self.client=a.test_client()
        self.origin=self.guard.origin
    def test_private_login_and_csrf(self):
        c=self.client; base=self.origin
        self.assertEqual(c.get('/studio',base_url=base).status_code,302)
        self.assertEqual(c.get('/api/session',base_url=base).status_code,403)
        self.assertEqual(c.post('/login',base_url=base,headers={'Origin':'https://wrong.example'},data={'password':self.guard.password}).status_code,403)
        response=c.post('/login',base_url=base,headers={'Origin':base},data={'password':self.guard.password})
        self.assertEqual(response.status_code,303)
        self.assertIn('Secure',response.headers['Set-Cookie'])
        self.assertEqual(c.get('/api/session',base_url=base).status_code,200)
        self.assertEqual(c.post('/api/action',base_url=base,headers={'Origin':base}).status_code,403)
        self.assertEqual(c.post('/api/action',base_url=base,headers={'Origin':base,'X-Local-Token':'csrf'}).status_code,200)
        self.assertEqual(c.get('/studio',base_url='https://wrong.example').status_code,403)
