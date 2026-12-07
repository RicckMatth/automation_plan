"""Application-level access control for a private Codespaces port."""
import os, re, secrets, hmac, hashlib
from pathlib import Path
from flask import request, jsonify, redirect, render_template_string

LOGIN_PAGE='''<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Automation Studio</title><link rel="stylesheet" href="/static/login.css"></head><body><main><small>WORKSPACE PRIVADO</small><h1>Automation Studio</h1><p>Informe a chave exibida no terminal do Codespaces.</p>{% if error %}<p role="alert">{{ error }}</p>{% endif %}<form method="post" action="/login"><input type="hidden" name="challenge" value="{{ challenge }}"><label for="password">Chave de acesso</label><input id="password" name="password" type="password" required autocomplete="off" autocapitalize="none" spellcheck="false"><button>Entrar no Studio</button></form><p>Use a porta privada e apenas dados de teste autorizados.</p></main></body></html>'''

def equal(a,b):
    return hmac.compare_digest(a.encode('utf-8'),b.encode('utf-8'))

class CodespaceGuard:
    def __init__(self, name, domain, folder):
        if not re.fullmatch(r'[a-zA-Z0-9-]+',name) or not re.fullmatch(r'[a-zA-Z0-9.-]+',domain):
            raise RuntimeError('Variáveis Codespaces inválidas.')
        self.host=f'{name}-8765.{domain}'.lower()
        self.origin='https://'+self.host
        self.folder=Path(folder).resolve()
        self.password=secrets.token_urlsafe(24)
        self.cookie=secrets.token_urlsafe(32)
        self.login_secret=secrets.token_bytes(32)

    @classmethod
    def from_env(cls):
        if os.getenv('CODESPACES','').lower()!='true':
            return None
        return cls(os.environ['CODESPACE_NAME'],os.environ['GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN'],Path(__file__).resolve().parent/'workspace_data')

    def signature(self, nonce):
        return hmac.new(self.login_secret,nonce.encode('utf-8'),hashlib.sha256).hexdigest()

    def login_page(self,error=None,status=200):
        from flask import make_response
        nonce=secrets.token_urlsafe(24)
        response=make_response(render_template_string(LOGIN_PAGE,challenge=self.signature(nonce),error=error),status)
        response.set_cookie('__Host-automation_login',nonce,secure=True,httponly=True,samesite='Strict',path='/',max_age=600)
        return response

    def protect(self, token):
        if request.host.lower() not in (self.host,self.host+':443','127.0.0.1:8765','localhost:8765'):
            return jsonify(error='Host não autorizado.'),403
        if request.path=='/login':
            if request.method=='GET':
                if equal(request.cookies.get('__Host-automation_cs',''),self.cookie):
                    return redirect('/studio')
                return self.login_page()
            if request.method!='POST':
                return jsonify(error='Método não permitido.'),405
            # The Codespaces proxy may remove or rewrite Origin. A signed
            # form challenge bound to a secure host-only cookie protects login
            # without relying on that forwarded header.
            nonce=request.cookies.get('__Host-automation_login','')
            challenge=request.form.get('challenge','')
            if not nonce or not equal(challenge,self.signature(nonce)):
                return self.login_page('Sessão de login expirada ou cookies bloqueados. Tente novamente nesta aba HTTPS.',403)
            if not equal(request.form.get('password','').strip(),self.password):
                return self.login_page('Chave incorreta. Copie somente a chave mais recente exibida no terminal, sem o rótulo.',403)
            r=redirect('/studio',code=303)
            r.set_cookie('__Host-automation_cs',self.cookie,secure=True,httponly=True,samesite='Strict',path='/')
            r.delete_cookie('__Host-automation_login',secure=True,httponly=True,samesite='Strict',path='/')
            return r
        if request.path=='/static/login.css' and request.method=='GET':
            return None
        if not equal(request.cookies.get('__Host-automation_cs',''),self.cookie):
            if request.method=='GET' and request.path in ('/','/studio'):
                return redirect('/login')
            return jsonify(error='Entre no Studio com a chave do terminal.'),403
        # Every API mutation requires a secret per-process token in a custom
        # header; same-origin authenticated session GET supplies it. No CORS.
        if request.method not in ('GET','HEAD','OPTIONS') and not equal(request.headers.get('X-Local-Token',''),token):
            return jsonify(error='Sessão de API inválida. Atualize a página.'),403
        return None
