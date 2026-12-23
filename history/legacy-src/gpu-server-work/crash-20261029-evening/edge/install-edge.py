from pathlib import Path
import hashlib,json,subprocess,os,datetime
here=Path(__file__).resolve().parent;pkg=here/'MicrosoftEdge.pkg';meta=json.loads((here/'official-package.json').read_text());assert os.geteuid()==0
assert hashlib.sha256(pkg.read_bytes()).hexdigest().upper()==meta['artifact']['Hash']
r=subprocess.run(['/usr/sbin/pkgutil','--check-signature',str(pkg)],capture_output=True,text=True,check=True);assert 'Microsoft Corporation (' in r.stdout and 'Developer ID Installer' in r.stdout,'安装包签名身份不符合预期';(here/'package-signature.txt').write_text(r.stdout)
assert not Path('/Applications/Microsoft Edge.app').exists(),'Edge已存在，先核对，停止覆盖'
r=subprocess.run(['/usr/sbin/installer','-pkg',str(pkg),'-target','/'],capture_output=True,text=True,timeout=300);(here/'installer.log').write_text(r.stdout+'\n'+r.stderr);assert r.returncode==0,r.stdout+r.stderr
app=Path('/Applications/Microsoft Edge.app');assert app.exists();subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',str(app)],check=True)
r=subprocess.run(['/usr/bin/codesign','-dv','--verbose=4',str(app)],capture_output=True,text=True,check=True);assert 'Microsoft Corporation (' in r.stderr;(here/'application-signature.txt').write_text(r.stderr)
(here/'installation.json').write_text(json.dumps({'time':datetime.datetime.now().astimezone().isoformat(),'version':meta['ProductVersion'],'app':str(app),'signature_verified':True,'state':'installed-awaiting-video-verification','default_browser_changed':False,'safari_import_performed':False},ensure_ascii=False,indent=2));print('Edge已安装，应用签名检查通过。未播放视频。')
