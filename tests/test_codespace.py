import unittest,re
from flask import Flask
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
    def challenge(self):
        response=self.client.get('/login',base_url=self.origin)
        self.assertEqual(response.status_code,200)
        return re.search(r'name="challenge" value="([^"]+)"',response.get_data(as_text=True)).group(1)
    def test_private_login_and_csrf(self):
        c=self.client; base=self.origin
        self.assertEqual(c.get('/studio',base_url=base).status_code,302)
        self.assertEqual(c.get('/api/session',base_url=base).status_code,403)
        self.assertEqual(c.post('/login',base_url=base,data={'password':self.guard.password}).status_code,403)
        challenge=self.challenge()
        self.assertEqual(c.post('/login',base_url=base,data={'password':self.guard.password,'challenge':'wrong'}).status_code,403)
        challenge=self.challenge()
        response=c.post('/login',base_url=base,data={'password':'  '+self.guard.password+'\n','challenge':challenge})
        self.assertEqual(response.status_code,303)
        self.assertIn('Secure',response.headers['Set-Cookie'])
        self.assertEqual(c.get('/api/session',base_url=base).status_code,200)
        self.assertEqual(c.post('/api/action',base_url=base).status_code,403)
        self.assertEqual(c.post('/api/action',base_url=base,headers={'X-Local-Token':'csrf'}).status_code,200)
        self.assertEqual(c.get('/studio',base_url='https://wrong.example').status_code,403)
    def test_proxy_rewritten_origin(self):
        challenge=self.challenge()
        response=self.client.post('/login',base_url=self.origin,headers={'Origin':'http://127.0.0.1:8765'},data={'password':self.guard.password,'challenge':challenge})
        self.assertEqual(response.status_code,303)
        self.assertEqual(self.client.post('/api/action',base_url=self.origin,headers={'Origin':'http://localhost:8765','X-Local-Token':'csrf'}).status_code,200)
    def test_wrong_password_returns_form(self):
        response=self.client.post('/login',base_url=self.origin,data={'password':'invalid','challenge':self.challenge()})
        self.assertEqual(response.status_code,403)
        self.assertIn('Chave incorreta',response.get_data(as_text=True))
        self.assertIn('name="challenge"',response.get_data(as_text=True))
    def test_challenge_requires_own_cookie(self):
        challenge=self.challenge()
        self.assertEqual(self.client.application.test_client().post('/login',base_url=self.origin,data={'password':self.guard.password,'challenge':challenge}).status_code,403)
