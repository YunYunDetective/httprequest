import argparse, http.server, threading, subprocess, shutil, time, pathlib, socket, hashlib, json
ROOT=pathlib.Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(); p.add_argument('--fault',action='store_true'); p.add_argument('--large',action='store_true'); p.add_argument('--case',choices=['large','large-unknown','reuse']); args=p.parse_args()
work=ROOT/'build_x86'/('download-test-'+str(time.time_ns())); work.mkdir(); (work/'data').mkdir()
verification=[]
PAYLOAD_BLOCK_SIZE=65536
PAYLOAD_PATTERN='shake256-block64k-v1'
def payload(offset, length):
 # Each block depends on its full 64-bit file position, including above 4GiB.
 parts=[]
 while length:
  block, within=divmod(offset, PAYLOAD_BLOCK_SIZE)
  data=hashlib.shake_256(PAYLOAD_PATTERN.encode('ascii')+block.to_bytes(8,'little')).digest(PAYLOAD_BLOCK_SIZE)
  count=min(length, PAYLOAD_BLOCK_SIZE-within)
  parts.append(data[within:within+count]); offset+=count; length-=count
 return b''.join(parts)
def check_payload(data, offset):
 expected=payload(offset,len(data))
 assert data==expected, f'Saved content mismatch at file offset {offset}'
 return expected

# Prove that short-write repetition, block reordering and 32-bit offset wrapping
# are distinguishable, rather than merely hashing identical repeated bytes.
assert payload(37,65536)==payload(0,65573)[37:]
for corrupt, offset in ((payload(0,37)*2,0),
                        (payload(65536,65536)+payload(0,65536),0),
                        (payload(0,17),4294967296)):
 try: check_payload(corrupt,offset)
 except AssertionError: pass
 else: raise AssertionError('Payload verifier accepted repeated/reordered/wrapped data')
print('PASS payload verifier rejects repetition, reordering and 4GiB wrapping',flush=True)
class Server(http.server.BaseHTTPRequestHandler):
 def log_message(self,*a): pass
 def do_HEAD(self):
  self.send_response(200); self.send_header('Content-Length','4294967313'); self.send_header('Connection','close'); self.end_headers()
 def do_POST(self):
  n=int(self.headers.get('Content-Length','0')); self.rfile.read(n)
  kind=self.path.strip('/')
  if kind=='headers-error': self.close_connection=True; return
  size={'known':65537,'empty':0,'unknown':32769,'truncated':100000,'abort':10000000,'large':4294967313,'large-unknown':4294967313,'invalid':7}.get(kind,4096)
  self.send_response(200)
  if kind not in ('unknown','large-unknown','invalid'): self.send_header('cOnTeNt-LeNgTh',str(size))
  if kind=='invalid': self.send_header('Content-Length','invalid')
  self.send_header('Connection','close'); self.end_headers()
  if kind=='truncated': size=12345
  offset=0
  try:
   while size:
    if kind in ('large','large-unknown') and size<=17: time.sleep(.25)
    n=min(size,PAYLOAD_BLOCK_SIZE); self.wfile.write(payload(offset,n)); offset+=n; size-=n
    if kind=='abort': time.sleep(.02)
  except (OSError,ConnectionError): pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Server)
threading.Thread(target=server.serve_forever,daemon=True).start()
shutil.copy2(ROOT/('build_download_fault' if args.fault else 'build_x86')/'Release'/'httprequest.dll',work/'httprequest.dll')
shutil.copy2('C:/Users/jun/work/m2dev/m2tools/m2storage/krkrz.exe',work/'runner.exe')
cases=['fault-zero','fault-write','fault-short','fault-partial-zero','fault-partial-write','fault-oversized'] if args.fault else ['known','empty','unknown','truncated','headers-error','abort','reuse']+(['large'] if args.large else [])
if args.case: cases=[args.case]
# Run each backend/case in a fresh engine, keeping files local to this test directory.
try:
 for api in (0,1):
  for case in cases:
   prefix=f'{api}-{case}'; output=work/(case+'.bin'); result=work/(prefix+'.txt'); abort=work/'aborted.txt'; ack=work/'deleted.txt'
   for f in (abort,ack):
    if f.exists(): f.unlink()
   storage='file://./'+str(work).replace('\\','/').replace(':','')
   tjs=r'''
try {
Debug.startLogToFile();
Plugins.link("DIR/httprequest.dll");
global.win = new Window();
global.req = new HttpRequest(win, false, "download-test", API);
// Removed API must no longer be readable.
var removed=false;
try { var unused=req.expectedLength; } catch(e) { removed=true; }
if(!removed) throw new Exception("expectedLength still exposed");
global.done=false;
global.lastReceived=0; global.lastPercent=0; global.over4GB=false;
global.progressCount=0; global.intermediate=false; global.progressLog=[];
global.finish=function(s) { if(done) return; done=true; [s].save("DIR/RESULT"); System.exit(); };
req.onProgress=function(upload,percent) {
 if (upload) return;
 var current=req.receivedLength;
 if(current < lastReceived || percent < lastPercent || percent > 100) finish("FAIL progress");
 progressCount++;
 if(percent>0 && percent<100) intermediate=true;
 if("CASE"=="large" && percent > current*100.0/4294967313+0.02) finish("FAIL percent exceeds received bytes");
 progressLog.add(current+","+percent);
 lastReceived=current; lastPercent=percent;
 if("CASE" == "large" && req.contentLength != 4294967313) finish("FAIL 64bit contentLength during progress");
 if(current > 4294967296) over4GB=true;
 if("CASE" == "abort") { req.abort(); ["aborted"].save("DIR/aborted.txt"); }
};
req.onReadyStateChange=function(state) {
 if(state != global.HttpRequest.LOADED) return;
 var c="CASE", expected=EXPECTED, received=RECEIVED;
 var message="status="+req.status+" received="+req.receivedLength+" contentLength="+req.contentLength+" text="+req.statusText;
 if(c == "abort") { finish("FAIL completion after abort "+message); return; }
 if(req.contentLength != expected) { finish("FAIL contentLength "+message); return; }
 if(c == "headers-error" || c == "truncated" || c == "fault-zero" || c == "fault-write" || c == "fault-partial-zero" || c == "fault-partial-write" || c == "fault-oversized") {
  if(req.status != 0 || req.statusText == "") { finish("FAIL error "+message); return; }
 } else if(req.status != 200) { finish("FAIL status "+message); return; }
 if((c == "large" || c == "large-unknown") && !over4GB) { finish("FAIL no progress above 4GB"); return; }
 if(req.receivedLength != received) { finish("FAIL received "+message); return; }
 if(c=="large" && (!intermediate || lastPercent!=100)) { finish("FAIL intermediate/final progress"); return; }
 message += " progress_events="+progressCount+" last_percent="+lastPercent;
 progressLog.save("DIR/RESULT.progress.csv");
 // The Python controller deletes the file before allowing the engine to exit.
 [message].save("DIR/aborted.txt");
};
req.open("POST","http://127.0.0.1:PORT/CASE");
req.send("a=1","DIR/CASE.bin");
} catch(e) { ["FAIL exception "+e.message].save("DIR/RESULT"); System.exit(); }
'''
   if case=='reuse': tjs=(ROOT/'tests'/'download-reuse.tjs').read_text(encoding='utf-8-sig')
   expected={'known':65537,'empty':0,'unknown':-1,'truncated':100000,'abort':10000000,'large':4294967313,'large-unknown':-1,'headers-error':-1}.get(case,4096)
   received={'reuse':0,'large-unknown':4294967313,'truncated':12345,'headers-error':0,'fault-zero':0,'fault-write':0,'fault-partial-zero':17,'fault-partial-write':17,'fault-oversized':0}.get(case,expected if expected>=0 else 32769)
   content_length = (received if api==0 else 0) if case in ('unknown','large-unknown') else max(0,expected)
   for k,v in {'DIR':storage,'API':api,'CASE':case,'RESULT':result.name,'PORT':server.server_port,'EXPECTED':content_length,'RECEIVED':received}.items(): tjs=tjs.replace(k,str(v))
   (work/'data'/'startup.tjs').write_text(tjs,encoding='utf-16'); (work/'startup.tjs').write_text(tjs,encoding='utf-16')
   si=subprocess.STARTUPINFO(); si.dwFlags|=subprocess.STARTF_USESHOWWINDOW; si.wShowWindow=0
   proc=subprocess.Popen([str(work/'runner.exe')],cwd=work,startupinfo=si)
   deadline=time.monotonic()+120; evidence=''
   try:
    while proc.poll() is None and time.monotonic()<deadline:
     if abort.exists() and not ack.exists():
      evidence=abort.read_text(encoding='utf-16').strip()
      actual=output.stat().st_size
      if case!='abort': assert actual==received,(case,actual,received)
      digest=None; expected_digest=None
      if case in ('large','large-unknown','fault-short','fault-partial-zero','fault-partial-write'):
       actual_hash=hashlib.sha256(); expected_hash=hashlib.sha256()
       offset=0
       with output.open('rb') as stream:
        while chunk:=stream.read(4*1024*1024):
         expected_chunk=check_payload(chunk,offset)
         actual_hash.update(chunk); expected_hash.update(expected_chunk); offset+=len(chunk)
       digest=actual_hash.hexdigest()
       expected_digest=expected_hash.hexdigest()
       assert digest==expected_digest, 'Saved content SHA256 mismatch'
       print(f'{api} {case} saved_bytes={actual} sha256={digest} matches sent content',flush=True)
      verification.append(dict(api=api,case=case,saved_bytes=actual,sha256=digest,expected_sha256=expected_digest,details=evidence))
      (work/'verification.json').write_text(json.dumps(dict(payload_pattern=PAYLOAD_PATTERN,dll_sha256=hashlib.sha256((work/'httprequest.dll').read_bytes()).hexdigest(),results=verification),indent=2),encoding='utf-8')
      output.unlink() # Windows refuses deletion when the stream still holds this file.
      ack.write_text('deleted')
      time.sleep(.5) # Give any stale completion a chance to run.
      if not result.exists(): result.write_text('PASS file deleted while engine alive',encoding='utf-16')
      proc.terminate(); proc.wait()
     time.sleep(.05)
    if proc.poll() is None: raise RuntimeError('engine timeout')
    if not result.exists(): raise RuntimeError(f'engine exited without result: code={proc.returncode}; artifacts={work}')
    r=result.read_text(encoding='utf-16').strip(); print(api,case,r,evidence,flush=True)
    assert r.startswith('PASS'),r
   finally:
    if proc.poll() is None: proc.kill(); proc.wait()
 print('PASS all; artifacts:',work,flush=True)
finally: server.shutdown()
