"""Separate upload-only HTTPS endpoint for a home network."""
import hashlib
import io
import json
import secrets
import socket
import threading
import time
from datetime import datetime, UTC, timedelta
from ipaddress import ip_address, ip_network

import psutil
import qrcode
from flask import Flask, request, abort, send_file, jsonify, render_template
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cheroot.wsgi import Server
from cheroot.ssl.builtin import BuiltinSSLAdapter
from zeroconf import ServiceInfo, Zeroconf, IPVersion

NETS=[ip_network(n) for n in ('192.168.0.0/16','10.0.0.0/8','172.16.0.0/12')]

class PhoneTLS(BuiltinSSLAdapter):
    """Report handshake failures without saving request data or client identifiers."""
    def wrap(self,sock):
        peer=sock.getpeername()[0]
        try:
            return super().wrap(sock)
        except Exception as error:
            reason=getattr(error.__cause__,'reason','') or ''
            if 'UNKNOWN_CA' in reason or 'CERTIFICATE' in reason:
                self.report(peer,'设备未接受证书，请在手机核对证书并检查信任设置')
            elif reason=='HTTP_REQUEST':
                self.report(peer,'采集端口需要 https，请用第二个二维码')
            else:
                self.report(peer,'安全连接中断，请先检查手机证书信任设置')
            raise

def local_ips():
    addrs=[]
    for name,entries in psutil.net_if_addrs().items():
        for e in entries:
            if e.family==socket.AF_INET and any(ip_address(e.address) in n for n in NETS):
                addrs.append((0 if name.lower() in ('wlan','wi-fi','ethernet','以太网') else 1,e.address))
    return [i for _,i in sorted(addrs)]

def png(img):
    out=io.BytesIO()
    img.save(out,'PNG')
    out.seek(0)
    return send_file(out,mimetype='image/png')

def certs(folder, ips):
    meta=folder/'phone.json'
    if meta.exists():
        return json.loads(meta.read_text())
    name='zhishu-'+secrets.token_hex(3)+'.local'
    now=datetime.now(UTC)
    end=now+timedelta(days=730)
    root_key=ec.generate_private_key(ec.SECP256R1())
    key=ec.generate_private_key(ec.SECP256R1())
    def cn(s):
        return x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,s)])
    issuer=cn('Zhishu Offline '+name.split('-')[1])
    def builder(subject,k,ca):
        return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
            .serial_number(x509.random_serial_number()).public_key(k.public_key())
            .not_valid_before(now-timedelta(days=1)).not_valid_after(end)
            .add_extension(x509.BasicConstraints(ca=ca,path_length=0 if ca else None),True)
            .add_extension(x509.KeyUsage(True,False,False,False,False,ca,ca,False,False),True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(k.public_key()),False))
    root=builder(issuer,root_key,True).sign(root_key,hashes.SHA256())
    leaf=(builder(cn(name),key,False)
         .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root_key.public_key()),False)
         .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]+[x509.IPAddress(ip_address(i)) for i in ips]),False)
         .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]),False)
         .sign(root_key,hashes.SHA256()))
    # Discard the signing key. Only the site key and public certificates are persisted.
    (folder/'site.key').write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    (folder/'site.pem').write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    (folder/'phone.cer').write_bytes(root.public_bytes(serialization.Encoding.DER))
    settings=dict(name=name,ips=ips,expires=str(end.date()),fingerprint=root.fingerprint(hashes.SHA256()).hex(':').upper())
    meta.write_text(json.dumps(settings))
    return settings

class Receiver:
    def __init__(self,folder,save):
        self.folder=folder
        self.save=save
        self.lock=threading.RLock()
        self.servers=[]
        self.zc=None
        self.until=0
        self.error=''
        # Preserve tokens issued before Android pairing was introduced.
        self.tokens={'iphone':folder/'paired','android':folder/'paired-android'}
        self.ips=[]
        self.last_contact=''

    def report(self,peer,message):
        if peer not in self.ips and any(ip_address(peer) in n for n in NETS):
            self.last_contact=time.strftime('%H:%M:%S')+' · '+message

    def forget(self,platform=None):
        with self.lock:
            for name,path in self.tokens.items():
                if platform is None or name==platform:
                    path.unlink(missing_ok=True)
            self.until=0

    def enable(self):
        with self.lock:
            ips=local_ips()
            if self.servers and ips==self.ips:
                return
            self.stop()
            if not ips:
                self.error='请先连接家庭 Wi-Fi 或热点，再重新开启。'
                return
            self.ips=ips
            self.meta=certs(self.folder,ips)
            self.error=''
            self.last_contact=''
            self.download=secrets.token_urlsafe(18)
            app=Flask('receiver',static_folder=None)
            app.config['MAX_CONTENT_LENGTH']=32*1024*1024
            def address_ok():
                return any(ip_address(request.remote_addr) in net for net in NETS)
            @app.before_request
            def check():
                if not address_ok() or request.host.split(':')[0] not in [self.meta['name'],*self.meta['ips']]:
                    abort(403)
                if request.method=='POST' and request.headers.get('Origin')!='https://'+request.host:
                    abort(403)
            @app.after_request
            def secure(r):
                r.headers['Content-Security-Policy']="default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'"
                r.headers['X-Content-Type-Options']='nosniff'
                r.headers['Cache-Control']='no-cache'
                return r
            @app.get('/')
            @app.get('/<file>')
            def index(file='phone.html'):
                if file=='check.png':
                    self.report(request.remote_addr,'HTTPS 检测请求已到达')
                    return send_file(self.folder.parent/'static'/'zhishu-180.png',
                                     mimetype='image/png',conditional=False)
                if file=='phone.html':
                    self.report(request.remote_addr,'手机采集页已送达')
                if file=='icon.png':
                    file='zhishu-192.png'
                if file in ('zhishu-180.png','zhishu-192.png','zhishu-512.png'):
                    return send_file(self.folder.parent/'static'/file,mimetype='image/png')
                if file not in ('phone.html','phone.js','phone.css','queue.js','sw.js','app.webmanifest'):
                    abort(404)
                types={'js':'text/javascript','css':'text/css','webmanifest':'application/manifest+json','html':'text/html'}
                return send_file(self.folder.parent/'static'/file,mimetype=types[file.rsplit('.',1)[-1]])
            @app.post('/pair')
            def pair():
                with self.lock:
                    if time.time()>self.until or self.tries<=0:
                        abort(403)
                    self.tries-=1
                    if not secrets.compare_digest(request.form.get('code','').encode(), self.code.encode()):
                        abort(403)
                    platform=request.form.get('platform','iphone')
                    if platform not in self.tokens:
                        abort(400)
                    self.until=0
                    token=secrets.token_urlsafe(32)
                    self.tokens[platform].write_text(hashlib.sha256(token.encode()).hexdigest())
                    return jsonify(token=token)
            @app.post('/upload')
            def upload():
                digest=hashlib.sha256(request.headers.get('X-Phone','').encode()).hexdigest()
                with self.lock:
                    if not any(path.exists() and secrets.compare_digest(path.read_text(),digest)
                               for path in self.tokens.values()):
                        abort(401)
                try:
                    return jsonify(id=self.save(True))
                except ValueError as e:
                    return jsonify(error=str(e)),400
            ca=Flask('public_cert',static_folder=None,template_folder=str(self.folder.parent/'templates'))
            @ca.get('/')
            @ca.get('/'+self.download+'/setup')
            def check_connection():
                if not address_ok() or request.host.split(':')[0] not in self.ips:
                    abort(403)
                self.report(request.remote_addr,'连接检测页已送达')
                nonce=secrets.token_urlsafe(18)
                host=ips[0] if ips[0] in self.meta['ips'] else self.meta['name']
                target=f'https://{host}:8743'
                # The public health page never gives out the QR-only certificate URL.
                cert=None
                if request.path!='/' and time.time()<self.until:
                    cert='/'+self.download+'/zhishu.cer'
                response=ca.make_response(render_template('connection.html',nonce=nonce,target=target,cert=cert))
                response.headers.update({
                    'Cache-Control':'no-store','Referrer-Policy':'no-referrer',
                    'Content-Security-Policy':f"default-src 'none'; img-src {target}; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
                })
                return response
            @ca.get('/'+self.download+'/zhishu.cer')
            def download():
                if time.time()>self.until or not address_ok():
                    abort(404)
                self.report(request.remote_addr,'已请求下载证书，仍需在手机安装并开启信任')
                response=send_file(self.folder/'phone.cer',mimetype='application/x-x509-ca-cert',conditional=False)
                response.headers['Cache-Control']='no-store'
                return response
            try:
                for port,site in [(8743,app),(8744,ca)]:
                    srv=Server(('0.0.0.0',port),site,numthreads=4,timeout=15)
                    srv.max_request_body_size=32*1024*1024
                    if port==8743:
                        srv.ssl_adapter=PhoneTLS(str(self.folder/'site.pem'),str(self.folder/'site.key'))
                        srv.ssl_adapter.report=self.report
                    srv.prepare()
                    self.servers.append(srv)
                    threading.Thread(target=srv.serve,daemon=True).start()
            except OSError:
                self.stop()
                self.error='手机服务启动失败，请检查 8743 和 8744 端口。'
                return
            try:
                self.zc=Zeroconf(interfaces=[ips[0]],ip_version=IPVersion.V4Only)
                self.zc.register_service(ServiceInfo('_https._tcp.local.',self.meta['name'][:-6]+'._https._tcp.local.',
                    addresses=[socket.inet_aton(ips[0])],port=8743,server=self.meta['name']+'.'))
            except Exception:
                self.error='无法广播本地域名，请用备用地址。'

    def stop(self):
        with self.lock:
            if self.zc:
                self.zc.close()
                self.zc=None
            for srv in self.servers:
                srv.stop()
            self.servers.clear()
            self.until=0

    def info(self,refresh=False):
        with self.lock:
            devices=[name for name,path in self.tokens.items() if path.exists()]
            out=dict(active=bool(self.servers),error=self.error,paired=bool(devices),devices=devices)
            if self.servers:
                if refresh:
                    self.until=time.time()+600
                    self.code=f'{secrets.randbelow(100000000):08}'
                    self.tries=10
                out.update(self.meta,ip=self.ips[0],last_contact=self.last_contact,code=self.code if time.time()<self.until else '',
                           issuer='Shiye Offline' if self.meta['name'].startswith('shiye-') else 'Zhishu Offline',
                           backup=self.ips[0] in self.meta['ips'])
            return out

    def qr(self,kind):
        if not self.servers:
            abort(404)
        url={'cert':f'http://{self.ips[0]}:8744/{self.download}/setup',
             'site':f'https://{self.meta["name"]}:8743/',
             'ip':f'https://{self.ips[0]}:8743/'}.get(kind)
        if not url:
            abort(404)
        return png(qrcode.make(url,box_size=6,border=3))
