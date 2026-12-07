"""Additional application-level access control for private Codespaces ports."""
import os, re, secrets, hmac
from pathlib import Path
from flask import request, jsonify, redirect, render_template_string

class CodespaceGuard:
    def __init__(self, name, domain, folder):
        if not re.fullmatch(r'[a-zA-Z0-9-]+',name) or not re.fullmatch(r'[a-zA-Z0-9.-]+',domain):
            raise RuntimeError('Variáveis Codespaces inválidas.')
        self.host=f'{name}-8765.{domain}'.lower()
        self.origin='https://'+self.host
        self.folder=Path(folder).resolve()
        self.password=secrets.token_urlsafe(24)
        self.cookie=secrets.token_urlsafe(32)

    @classmethod
    def from_env(cls):
        if os.getenv('CODESPACES','').lower()!='true':
            return None
        return cls(os.environ['CODESPACE_NAME'],os.environ['GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN'],Path(__file__).resolve().parent/'workspace_data')

    def protect(self, token):
        if request.host.lower() not in (self.host,self.host+':443','127.0.0.1:8765','localhost:8765'):
            return jsonify(error='Host não autorizado.'),403
        if request.path=='/login':
            if request.method=='POST':
                if request.headers.get('Origin')!=self.origin or not hmac.compare_digest(request.form.get('password',''),self.password):
                    return 'Acesso não autorizado. Confira a chave no terminal.',403
                r=redirect('/studio',code=303)
                r.set_cookie('automation_cs',self.cookie,secure=True,httponly=True,samesite='Strict',path='/')
                return r
            return render_template_string('''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Automation Studio</title><link rel="stylesheet" href="/static/login.css"><main><small>WORKSPACE PRIVADO</small><h1>Automation Studio</h1><p>Informe a chave exibida no terminal do Codespaces.</p><form method="post" action="/login"><label for="password">Chave de acesso</label><input id="password" name="password" type="password" required autocomplete="off"><button>Entrar no Studio</button></form><p>Use a porta privada e apenas dados de teste autorizados.</p></main></html>''')
        if request.path=='/static/login.css' and request.method=='GET':
            return None
        if not hmac.compare_digest(request.cookies.get('automation_cs',''),self.cookie):
            if request.method=='GET' and request.path in ('/','/studio'):
                return redirect('/login')
            return jsonify(error='Entre no Studio com a chave do terminal.'),403
        if request.method=='POST' and (request.headers.get('Origin')!=self.origin or not hmac.compare_digest(request.headers.get('X-Local-Token',''),token)):
            return jsonify(error='Requisição não autorizada.'),403
        return None
