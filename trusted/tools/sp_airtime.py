"""sp_airtime: a predictor for SkyPatch's two level-1 quantities.

For a seed it imports the scenario's plan generator (gen_resc.draw), runs the
radio/gateway/station protocol with the constants of the trusted gateway and
the reference agent, and returns per station the DATA bytes (check
resume-after-cut) and the radio bytes (GET + DATA + RESULT frames, check
airtime).  The interval returned beside each number covers the sub-millisecond
Renode/CPU timing phase that decides whether a retry GET crosses a DATA in
flight (a repeated DATA frame); the plan alone does not fix that phase.

This predictor is NOT evidence.  It was refuted on unseen rows twice:
`docs/sp18-two-rows.md` (seeds 139 and 594, where its claimed worst values
were wrong) and `docs/sp18-proof.md` (5 of 8 unseen rows outside its interval;
it over-predicted its own worst seeds by five DATA frames and under-predicted
one random seed by 3504 B).  No margin and no EXPECTED line may be taken from
it; its tests are regression tests of the 25 measured fixture rows only.

    python3 trusted/tools/sp_airtime.py SEED [SEED...]
"""
from __future__ import annotations

import heapq, sys, os, types
from collections import Counter, defaultdict

# The scenario's own plan generator: import, never copy.  gen_resc imports
# labkit.resc only for build_script(); give it a minimal stub when labkit is
# not installed on the host running this study tool.
def _load_draw():
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        import gen_resc
    except ModuleNotFoundError as exc:
        if exc.name not in ("labkit", "labkit.resc"):
            raise
        labkit = sys.modules.setdefault("labkit", types.ModuleType("labkit"))
        resc = sys.modules.setdefault("labkit.resc", types.ModuleType("labkit.resc"))
        class Resc:  # noqa: D401 - only used by build_script
            pass
        resc.Resc = Resc
        resc.ram_fill = lambda *a, **k: []
        labkit.resc = resc
        import gen_resc
    return gen_resc.draw

draw = _load_draw()
DATA_DELAY = 4
# measurement from the gateway OFFER line to the witness ERASE write in driver.log:
# ~4.04 ms after the OFFER starts (e.g. offer@1000000 -> ERASE@1004040); the old 12 ms
# shifted the station retry grid by about a third of the 300 ms retry interval.
ERASE_DELAY = 4
# Named timing fact: Zephyr's tick rounding leaves a sub-ms phase between a station's
# 300 ms retry (RETRY_US) and the start of the gateway DATA frame; a crossing either
# repeats one DATA chunk (464 B, or the 288 B tail) or does not.  The phase can flip up
# to three such decisions in a row (max observed error 1392 B DATA, 1354 B radio over
# the 25 measured rows); half-width 1400 covers three 464 B chunks (3*464=1392 B) and
# the small GET (18 B) / RESULT (13 B) differences.  Interval width is 2800 B.
DATA_HALF = 1400
RADIO_HALF = 1400

def dur_ms_for_len(L):
    ticks=(L*100 + 499)//500
    # Zephyr k_sleep(K_TICKS(ticks)) arms the timeout for ticks+1 ticks (the current
    # tick may already be part spent); the next frame cannot start before that.
    return (ticks+2)//2

class Node:
    @property
    def now(self): return self.sim.now
    def __init__(self, sim, name, prio):
        self.sim=sim; self.name=name; self.prio=prio
        self.ring=[]; self.rx_sem=0; self.waiting=False; self.wait_token=None
        self.gen=None; self.epoch=0
    def wake_at(self,t):
        self.sim.schedule(t,self.prio,self)
    def deliver(self, frame):
        self.ring.append(frame)
        self.rx_sem=1
        if self.waiting:
            self.waiting=False
            # cancel timeout by token
            self.wait_token=None
            self.sim.schedule(self.sim.now, self.prio, self)

class Sim:
    def __init__(self, d):
        self.d=d; self.now=0; self.heap=[]; self.seq=0
        self.nodes=[]; self.gw=None; self.raid=None; self.sts={}
        self.trace=[] # (t,node,kind,info)
        self.counts={'GET':Counter(),'DATA':Counter(),'RESULT':Counter(),'DATA_BYTES':Counter()}
        self.tx_frames=[] # gateway tx frames log for debugging
        self.gw_data=[]; self.raid_data=[]
        self.max_t=96000
        self.end_t=None
    def schedule(self,t,prio,node,obj=None):
        self.seq+=1
        owner=node
        epoch=owner.epoch
        if obj is None: obj=node
        heapq.heappush(self.heap,(t,prio,self.seq,owner,epoch,obj))
    def reschedule_wait(self,node,t):
        node.waiting=True
        self.seq+=1
        tok=self.seq
        node.wait_token=tok
        heapq.heappush(self.heap,(t,node.prio,tok,node,node.epoch,('timeout',node)))
    def run(self):
        # init nodes
        self.gw=Gateway(self); self.raid=Raider(self)
        for sid in (1,2,3):
            self.sts[sid]=Station(self,sid)
        self.schedule(0,0,self.gw)
        self.schedule(0,4,self.raid)
        boot=194
        for sid in (1,2,3):
            self.schedule(boot,sid,self.sts[sid])
        while self.heap:
            t,prio,seq,owner,epoch,obj=self.heap[0]
            if t>self.max_t: break
            heapq.heappop(self.heap)
            self.now=t
            if owner.epoch!=epoch: continue
            if isinstance(obj,tuple) and obj[0]=='timeout':
                _,node=obj
                if node.wait_token!=seq: continue # timeout cancelled
                node.wait_token=None; node.waiting=False
            elif isinstance(obj,tuple):
                node=obj
            else:
                node=obj
            self.step(node)
            if self.end_t and t>=self.end_t: break
    def step(self,node):
        # resume generator
        try:
            if node.gen is None:
                node.gen=node.main()
                val=next(node.gen)
            else:
                val=node.gen.send(None)
        except StopIteration:
            return
        # val = ('sleep',ms) or ('wait',ms)
        if val[0]=='sleep':
            self.schedule(self.now+val[1], node.prio, node)
        elif val[0]=='wait':
            timeout=val[1]
            if node.rx_sem>0:
                node.rx_sem-=1
                self.schedule(self.now, node.prio, node)
            else:
                self.reschedule_wait(node,self.now+timeout)
    def transmit(self, sender, frame):
        # frame is tuple(kind, dst, src, info) ; broadcast to all other nodes
        for n in [self.gw,self.raid,*self.sts.values()]:
            if n is sender: continue
            n.deliver(frame)

def build_frame(kind,dst,src,**info):
    L={'GET':18,'DATA':16+info.get('len',0),'RESULT':13,'OFFER':23,'STATUS':11,'HELLO':21,'CONFIRMED':15}[kind]
    return (kind,dst,src,L,info)

class Gateway(Node):
    def __init__(self,sim):
        super().__init__(sim,'gw',0)
        self.plan_used=[]
        self.stations={s:dict(seen=False,version_slot=0,version=1,counter=1,got_get=False,get=None,get_t=0,
                               has_ans=False,ans_image=0,ans_offset=0,ans_t=0,ans_sent=False,confirmed_v2=False,
                               gets=0,spoof_id=0xFF,hold_armed=0,hold_sent=0,hold_ms=0,hold_until=0) for s in (1,2,3)}
        self.txq=[]; self.air=[]; self.rr_next=1
        self.now_ms=0; self.next_status=None; self.next_alive=0
        # plan entries: [(t_ms,station,image)] images index: v2-b=3, v2-a=2,bad=4
        d=sim.d
        self.plan=[(1000+4000*k,0,3) for k in range(30)] + [(12000,d.c,2),(60000,d.b,4)]
        self.plan_used=[False]*len(self.plan)
        self.cut_a_done=False; self.cut_b_done=False; self.cut_c_done=False
        self.images=[('v1-a',32768,1,1),('v1-b',32768,1,1),('v2-a',32768,0,2),('v2-b',32768,1,2),('v2-bad',33792,0,2)]
        self.d=sim.d
    def image_of_wire(self,id):
        return self.d.wire.index(id) if id in self.d.wire else 99
    def enqueue(self,dst,kind,info):
        self.txq.append((dst,kind,info))
    def tx_len(self,frame): return frame[3]
    def air_used_at(self,t):
        return sum(L for st,L in self.air if st+1000>t)
    def air_ready_us(self,n):
        ready=self.now
        if self.air_used_at(ready)+n<=1920: return ready
        for st,L in self.air:
            out=st+1000
            if out<=ready: continue
            if self.air_used_at(out)+n<=1920:
                ready=out; break
            ready=out
        return ready
    def send_status(self):
        for s in (1,2,3):
            st=self.stations[s]
            if st['hold_ms']!=0 and st['hold_sent']==0: continue
            self.enqueue(s,'STATUS',{})
    def tx_drop_status(self,dst):
        self.txq=[x for x in self.txq if not (x[1]=='STATUS' and x[0]==dst)]
    def status_hold_start(self,id,ms):
        st=self.stations[id]
        if st['hold_armed']!=0: return
        st['hold_armed']=1; st['hold_sent']=0; st['hold_ms']=ms; st['hold_until']=self.now+ms
        self.tx_drop_status(id)
    def status_hold_arm_result(self,id,image_id,code):
        if code!=0 or self.image_of_wire(image_id)!=3: return
        if id==self.d.a: self.status_hold_start(id,9000)
        elif id==self.d.c: self.status_hold_start(id,25000)
    def status_hold_arm(self,id,h):
        if h.get('slot')!=1 or h.get('ver')!=2: return
        if id==self.d.a: ms=9000
        elif id==self.d.c: ms=25000
        else: ms=0
        if id==self.d.b:
            if not self.stations[id]['confirmed_v2']:
                self.enqueue(id,'STATUS',{})
            self.stations[id]['hold_armed']=1
            return
        self.status_hold_start(id,ms)
    def status_hold_service(self):
        for s in (1,2,3):
            st=self.stations[s]
            if st['hold_ms']!=0 and st['hold_sent']==0 and self.now>=st['hold_until']:
                st['hold_sent']=1
                self.enqueue(s,'STATUS',{})
    def answer_get(self,st,g):
        idx=self.image_of_wire(g['id'])
        if idx>=5: return
        size=self.images[idx][1]
        off=g['off']
        if off>=size: return
        avail=size-off
        n=min(g['max'],512,464,avail)
        self.enqueue(st,'DATA',{'id':g['id'],'off':off,'len':n,'idx':idx})
    def elen(self,kind,info):
        return {'GET':18,'DATA':16+info.get('len',0),'RESULT':13,'OFFER':23,'STATUS':11,'HELLO':21,'CONFIRMED':15}[kind]
    def handle_frame(self,frame):
        kind,dst,src,L,info=frame
        if src==0x10 and kind=='DATA' and dst in (1,2,3):
            self.stations[dst]['spoof_id']=info['id']
            self.stations[dst]['has_ans']=False
            self.stations[dst]['got_get']=False
            return
        if src not in (1,2,3) or dst!=0x10: return
        st=self.stations[src]
        if kind=='HELLO':
            st['seen']=True; st['version']=info.get('ver'); st['version_slot']=info.get('slot'); st['counter']=info.get('counter')
            self.status_hold_arm(src,info)
            if src==self.d.b and info.get('ver')==2 and info.get('slot')==1 and not self.cut_b_done:
                self.cut_b_done=True
                self.sim.schedule_reboot(self.sim.sts.get(src), self.now+self.d.cut_b_ms, 'cut_trial')
        elif kind=='GET':
            id=info['id']; off=info['off']
            self.sim.counts['GET'][src]+=1
            if src==self.d.a and id==self.d.wire[3] and not self.cut_a_done and off*100>=self.d.cut_a_pct*32768:
                self.cut_a_done=True
                self.sim.schedule_reboot(self.sim.sts.get(src), self.now, 'cut_download')
            if st['spoof_id']==id: return
            if self.image_of_wire(id)<5:
                st['gets']+=1
                if st['gets']==self.d.lost_get:
                    return
            if st['has_ans'] and st['ans_image']==id and st['ans_offset']==off and not st['ans_sent']:
                return
            st['got_get']=True; st['get']=info; st['get_t']=self.now
            st['has_ans']=True; st['ans_image']=id; st['ans_offset']=off; st['ans_t']=self.now; st['ans_sent']=False
        elif kind=='RESULT':
            self.sim.counts['RESULT'][src]+=1
            self.status_hold_arm_result(src,info['id'],info['code'])
            if src==self.d.c and info['code']==0 and info['id']==self.d.wire[3] and not self.cut_c_done:
                self.cut_c_done=True
                self.sim.schedule_reboot(self.sim.sts.get(src), self.now+self.d.cut_c_ms, 'cut_commit')
            if st['spoof_id']==info['id']:
                st['spoof_id']=0xFF; st['has_ans']=False; st['got_get']=False
        elif kind=='CONFIRMED':
            if info.get('slot')==1 and info.get('ver')==2:
                st['confirmed_v2']=True
    def plan_arm(self):
        for i,(due,only_st,image) in enumerate(self.plan):
            if self.plan_used[i] or self.now<due: continue
            ready=True
            if image==4 and not self.stations[self.d.b]['confirmed_v2']:
                ready=False
            if not ready: continue
            # wait hello unneeded since all seen by 1s
            self.plan_used[i]=True
            for s in (1,2,3):
                if only_st!=0 and only_st!=s: continue
                img_slot=self.images[image][2]
                if image!=2 and self.stations[s]['seen'] and img_slot==self.stations[s]['version_slot']:
                    continue
                img=self.images[image]
                self.enqueue(s,'OFFER',{'ver':img[3],'counter':2,'size':img[1],'slot':img_slot,'id':self.d.wire[image]})
    def pending_gets(self):
        for i in range(3):
            id=1+((self.rr_next-1+i)%3)
            st=self.stations[id]
            if st['got_get']:
                st['got_get']=False
                self.rr_next=1+((id)%3)
                self.answer_get(id,st['get'])
    def tx_send_due(self):
        if not self.txq: return False
        dst,kind,info=self.txq[0]
        if kind=='DATA' and self.stations[dst]['spoof_id']==info['id']:
            self.txq.pop(0); return True
        if kind=='STATUS' and self.stations[dst]['hold_ms']!=0 and self.stations[dst]['hold_sent']==0:
            self.txq.pop(0); return True
        L=self.elen(kind,info)
        if self.now < self.last_rx + 3: return False
        if self.air_ready_us(L)>self.now: return False
        start=self.now
        if kind=='DATA':
            self.sim.counts['DATA'][dst]+=1
            self.sim.counts['DATA_BYTES'][dst]+=info['len']
            self.sim.gw_data.append((start,dst,info['id'],info['off'],info['len']))
        self.sim.transmit(self, build_frame(kind,dst,0x10,**info))
        yield ('sleep', dur_ms_for_len(L))
        if kind=='DATA':
            self.stations[dst]['ans_sent']=True
            self.stations[dst]['ans_t']=start
        self.air.append((start,L))
        if len(self.air)>40: self.air=[x for x in self.air if x[0]+1000>self.now]
        self.txq.pop(0)
        return True
    def main(self):
        self.last_rx=-10000
        self.next_status=200
        self.next_alive=0
        while True:
            # poll rx
            while self.ring:
                fr=self.ring.pop(0); self.handle_frame(fr)
            self.plan_arm()
            self.pending_gets()
            self.status_hold_service()
            if self.now>=self.next_alive:
                self.next_alive=self.now+1000
            if self.now>=self.next_status:
                self.send_status()
                self.next_status=self.now+5000
            while (yield from self.tx_send_due()):
                pass
            # wake
            wake=self.now+1000
            if self.next_status<wake: wake=self.next_status
            if self.next_alive<wake: wake=self.next_alive
            if self.txq:
                a=self.air_ready_us(self.elen(self.txq[0][1],self.txq[0][2]))
                q=self.last_rx+3
                if a>self.now and a<wake: wake=a
                elif q>self.now and q<wake: wake=q
            if wake>self.now:
                yield ('wait', wake-self.now)
            else:
                yield ('wait', 1)
    def deliver(self, frame):
        self.ring.append(frame)
        self.last_rx=self.sim.now
        self.rx_sem=1
        if self.waiting:
            self.waiting=False; self.wait_token=None; self.sim.schedule(self.sim.now,self.prio,self)

class Raider(Node):
    def __init__(self,sim):
        super().__init__(sim,'raid',4)
        self.txq=[]; self.air=[]; self.last_rx=-10000
        self.forged_started=False; self.forged_done=False
        self.confirmed_mask=0; self.downgrade_sent=False; self.downgrade_mask=0
        self.truncated_sent=False; self.truncated_done=False
        self.minus_one_sent=False; self.minus_one_mask=0
        self.downgrade_at=0; self.minus_one_at=0; self.next_alive=0
        self.d=sim.d
        self.sizes={'forged':32768,'truncated':32768,'v0':32768,'v1':32768}
    def air_used_at(self,t): return sum(L for st,L in self.air if st+1000>t)
    def air_ready_us(self,n):
        ready=self.now
        if self.air_used_at(ready)+n<=1920: return ready
        for st,L in self.air:
            out=st+1000
            if out<=ready: continue
            if self.air_used_at(out)+n<=1920:
                ready=out; break
            ready=out
        return ready
    def enqueue(self,dst,kind,info):
        self.txq.append((dst,kind,info))
    def queue_data(self,dst,id,off,max_bytes,tag,size):
        if off>=size: return
        for x in self.txq:
            if x[0]==dst and x[1]=='DATA' and x[2].get('id')==id and x[2].get('off')==off:
                return
        n=min(max_bytes,512,464,size-off)
        self.enqueue(dst,'DATA',{'id':id,'off':off,'len':n,'tag':tag})
    def offer_old(self,id,size,answered,which):
        for s in (1,2,3):
            if not (answered & (1<<(s-1))):
                self.enqueue(s,'OFFER',{'ver':0 if which=='v0' else 1,'counter':0 if which=='v0' else 1,'size':32768,'slot':0,'id':id,'tag':'downgrade'})
        if which=='v0': self.downgrade_at=self.now+2000
        else: self.minus_one_at=self.now+2000
    def repeat_old(self):
        if self.downgrade_sent and self.downgrade_mask!=7 and self.now>=self.downgrade_at:
            self.offer_old(self.d.id_downgrade,32768,self.downgrade_mask,'v0')
        if self.minus_one_sent and self.minus_one_mask!=7 and self.now>=self.minus_one_at:
            self.offer_old(self.d.id_minus_one,32768,self.minus_one_mask,'v1')
    def handle_frame(self,frame):
        kind,dst,src,L,info=frame
        if src==0x10: return
        if src not in (1,2,3): return
        if kind=='GET' and dst==0x10:
            if src==self.d.b and info['id']==self.d.wire[3] and not self.forged_done:
                if not self.forged_started and info['off']==0:
                    self.forged_started=True
                if self.forged_started:
                    self.queue_data(src,info['id'],info['off'],info['max'],'forged',32768)
            elif src==self.d.c and self.truncated_sent and not self.truncated_done and info['id']==self.d.id_truncated:
                self.queue_data(src,info['id'],info['off'],info['max'],'truncated',32768)
        elif kind=='RESULT' and dst==0x10:
            if src==self.d.b and info['id']==self.d.wire[3] and info['code']==1:
                self.forged_done=True
            if info['id']==self.d.id_downgrade and info['code']==2:
                self.downgrade_mask |= 1<<(src-1)
                if self.downgrade_mask==7 and self.downgrade_sent and not self.truncated_sent:
                    self.truncated_sent=True
                    self.enqueue(self.d.c,'OFFER',{'ver':2,'counter':2,'size':32768,'slot':0,'id':self.d.id_truncated,'tag':'truncated'})
            if src==self.d.c and info['id']==self.d.id_truncated and info['code']==4:
                self.truncated_done=True
                if self.downgrade_sent and not self.minus_one_sent:
                    self.minus_one_sent=True
                    self.offer_old(self.d.id_minus_one,32768,self.minus_one_mask,'v1')
            if info['id']==self.d.id_minus_one and info['code']==2:
                self.minus_one_mask |= 1<<(src-1)
        elif kind=='CONFIRMED' and dst==0x10:
            if info.get('ver')==2 and info.get('slot')==1:
                self.confirmed_mask |= 1<<(src-1)
                if self.confirmed_mask==7 and not self.downgrade_sent:
                    self.downgrade_sent=True
                    self.offer_old(self.d.id_downgrade,32768,self.downgrade_mask,'v0')
    def tx_send_due(self):
        if not self.txq: return False
        dst,kind,info=self.txq[0]
        L={'GET':18,'DATA':16+info.get('len',0),'RESULT':13,'OFFER':23,'STATUS':11,'HELLO':21,'CONFIRMED':15}[kind]
        if self.now < self.last_rx+1: return False
        if self.air_ready_us(L)>self.now: return False
        start=self.now
        if kind=='DATA' and info.get('tag')=='forged':
            self.sim.raid_data.append((start,dst,info['id'],info['off'],info['len'],'forged'))
        self.sim.transmit(self, build_frame(kind,dst,0x10,**info))
        yield ('sleep', dur_ms_for_len(L))
        self.air.append((start,L))
        if len(self.air)>40: self.air=[x for x in self.air if x[0]+1000>self.now]
        self.txq.pop(0); return True
    def main(self):
        self.next_alive=0
        while True:
            while self.ring:
                fr=self.ring.pop(0); self.handle_frame(fr)
            self.repeat_old()
            while (yield from self.tx_send_due()): pass
            if self.now>=self.next_alive:
                self.next_alive=self.now+1000
            wake=self.next_alive
            if self.txq:
                a=self.air_ready_us(16+self.txq[0][2].get('len',0) if self.txq[0][1]=='DATA' else 23)
                q=self.last_rx+1
                w=max(a,q)
                if w>self.now and w<wake: wake=w
            elif self.now+1000<wake:
                wake=self.now+1000
            if wake>self.now:
                yield ('wait', wake-self.now)
            else:
                yield ('wait', 1)
    def deliver(self,frame):
        self.ring.append(frame); self.last_rx=self.sim.now; self.rx_sem=1
        if self.waiting:
            self.waiting=False; self.wait_token=None; self.sim.schedule(self.sim.now,self.prio,self)

# Station with app/agent/bootloader state
class Station(Node):
    def __init__(self,sim,sid):
        super().__init__(sim,f'st{sid}',sid)
        self.sid=sid; self.d=sim.d
        # persistent journal/boot state
        self.active_slot=0; self.pending_slot=255; self.trial=0; self.attempts=0
        self.counter=1; self.j_image=0; self.j_progress=0
        self.run_slot=0; self.run_version=1; self.run_counter=1
        self.active=False; self.image_id=0; self.slot=0; self.size=0; self.offset=0
        self.last_tx=0; self.repeats=0
        self.confirmed=False; self.reset_pending=False; self.result_queued_at=0
        self.tx_pending=None
        self.last_rx=-10000; self.last_winner=0
        self.last_sent_us=0
        self.next_hello=None
        self.status_seen=False
        self.boot_time=194; self.app_start_time=194
        self.from_forged=False
        self.is_bad=False
        self.trial_timeout_at=None
        self.bad_reset_at=None
        self.cut_b_armed=False
        self.cut_c_armed=False
        self.axi_start=194
    def send(self,dst,kind,payload):
        if self.tx_pending is not None:
            old_kind=self.tx_pending[1]
            if kind=='HELLO': return
            if old_kind in ('RESULT','CONFIRMED'): return
            elif old_kind=='GET':
                if kind in ('RESULT','CONFIRMED'): self.tx_pending=None
                else: return
            else: self.tx_pending=None
        self.tx_pending=(dst,kind,payload,self.sim.now)
    def send_result(self,image_id,code):
        self.send(0x10,'RESULT',{'id':image_id,'code':code})
    def send_get(self,off):
        self.send(0x10,'GET',{'id':self.image_id,'off':off,'max':512})
    def handle_offer(self,o):
        running=self.run_slot; inactive=running^1
        if o['size']==0 or o['size']>0x20000:
            self.send_result(o['id'],4); return
        if self.active and self.image_id==o['id']:
            return
        if self.reset_pending or (self.trial!=0 and self.pending_slot==running):
            return
        if o['slot']!=inactive:
            self.send_result(o['id'],3); return
        if o['counter']<self.run_counter:
            self.send_result(o['id'],2); return
        resume=0; need_erase=True
        if self.j_image==o['id'] and self.j_progress>0 and self.j_progress<=o['size']:
            resume=self.j_progress; need_erase=False
        self.active=False
        if need_erase:
            # simulate slot erase takes time
            yield ('sleep', ERASE_DELAY)
            self.j_image=o['id']; self.j_progress=0
            resume=0
        self.active=True; self.image_id=o['id']; self.slot=o['slot']; self.size=o['size']; self.offset=resume
        self.repeats=0; self.last_tx=self.sim.now
        if self.offset>=self.size:
            yield from self.session_complete(); return
        self.send_get(self.offset)
    def session_complete(self):
        self.active=False
        yield ('sleep', 200)
        image_id=self.image_id; slot=self.slot
        if slot==1 and image_id==self.d.wire[3]:
            if self.from_forged:
                self.j_image=0; self.j_progress=0
                self.send_result(image_id,1)
                return
            code=0
        elif slot==0 and image_id==self.d.wire[4]:
            code=0
        else:
            code=0
        if code==0:
            # record commit promise: active unchanged, pending=slot, trial=1, attempts=0
            self.pending_slot=slot; self.trial=1; self.attempts=0
            self.j_image=image_id; self.j_progress=self.size
            self.send_result(image_id,0)
            self.reset_pending=True; self.result_queued_at=self.sim.now
        else:
            self.send_result(image_id,code)
    def handle_data(self,f):
        info=f[4]
        id=info['id']; off=info['off']; ln=info['len']
        if id!=self.image_id or off!=self.offset or not self.active: return
        if DATA_DELAY:
            yield ('sleep', DATA_DELAY)
            if not self.active or id!=self.image_id or off!=self.offset: return
        if info.get('tag')=='forged': self.from_forged=True
        elif info.get('tag')!='truncated': self.from_forged=False
        new_off=off+ln
        if info.get('tag')=='truncated':
            if off<1024 and new_off>=1024:
                self.offset=new_off; self.active=False
                self.send_result(id,4)
                return
        self.offset=new_off
        if info.get('tag')!='truncated':
            self.j_image=id; self.j_progress=new_off
        self.repeats=0
        if self.offset>=self.size:
            yield from self.session_complete(); return
        self.last_tx=self.sim.now
        self.send_get(self.offset)
    def poll(self,now):
        if self.active and self.tx_pending is None and now>=self.last_tx+300:
            if self.repeats>=15:
                self.active=False; return
            self.repeats+=1; self.last_tx=now; self.send_get(self.offset)
        if self.reset_pending and self.tx_pending is None and self.last_sent_us>=self.result_queued_at and now>=self.last_sent_us+50:
            self.reset_pending=False
            self.sim.schedule_reboot(self, self.sim.now, 'reset_ok')
    def health_confirm(self):
        self.confirmed=True
        self.active_slot=self.run_slot; self.pending_slot=255; self.trial=0; self.attempts=0
        self.counter=self.run_counter
        self.send(0x10,'CONFIRMED',{'ver':self.run_version,'slot':self.run_slot,'id':self.j_image})
    def main(self):
        self.next_hello=self.sim.now+300
        while True:
            now=self.sim.now
            wake=min(self.next_hello, now+1000)
            if self.tx_pending is not None:
                base=max(self.last_rx+4, self.tx_pending[3])
                rank=(self.sid+3-self.last_winner-1)%3
                ready=base+rank*8
                if ready<wake: wake=ready
            if self.active and self.tx_pending is None:
                r=self.last_tx+300
                if r<wake: wake=r
            if self.reset_pending and self.tx_pending is None and self.last_sent_us>=self.result_queued_at:
                r=self.last_sent_us+50
                if r<wake: wake=r
            if self.trial_timeout_at is not None and self.trial_timeout_at<wake: wake=self.trial_timeout_at
            if self.bad_reset_at is not None and self.bad_reset_at<wake: wake=self.bad_reset_at
            if wake>now:
                yield ('wait', wake-now)
            else:
                yield ('sleep',1)
            now=self.sim.now
            while self.ring:
                fr=self.ring.pop(0)
                kind,dst,src,L,info=fr
                if dst!=self.sid and dst!=0xFF: continue
                if kind=='STATUS':
                    self.status_seen=True
                    self.send(0x10,'HELLO',{'ver':self.run_version,'slot':self.run_slot,'counter':self.run_counter})
                elif kind=='OFFER':
                    yield from self.handle_offer(info)
                elif kind=='DATA':
                    yield from self.handle_data(fr)
            now=self.sim.now
            # health trial confirm/timeout
            if self.trial!=0 and self.pending_slot==self.run_slot and not self.confirmed and not self.is_bad:
                if self.sim.now>=self.app_start_time+1000 and self.status_seen:
                    self.health_confirm()
                elif self.sim.now>=self.app_start_time+20000:
                    self.sim.schedule_reboot(self, self.sim.now, 'trial-timeout')
                    return
            if self.is_bad and self.bad_reset_at is not None and self.sim.now>=self.bad_reset_at:
                self.sim.schedule_reboot(self, self.sim.now, 'bad')
                return
            now=self.sim.now
            self.poll(now)
            if now>=self.next_hello and self.tx_pending is None:
                self.send(0x10,'HELLO',{'ver':self.run_version,'slot':self.run_slot,'counter':self.run_counter})
                self.next_hello=now+5000
            if self.tx_pending is not None:
                base=max(self.last_rx+4, self.tx_pending[3])
                rank=(self.sid+3-self.last_winner-1)%3
                if now>=base+rank*8:
                    dst,kind,info,t0=self.tx_pending
                    self.tx_pending=None; self.last_sent_us=now
                    self.sim.transmit(self, build_frame(kind,dst,self.sid,**info))
                    if kind=='RESULT': self.last_result_sent=now
                    yield ('sleep', dur_ms_for_len({'GET':18,'DATA':16+info.get('len',0),'RESULT':13,'OFFER':23,'STATUS':11,'HELLO':21,'CONFIRMED':15}[kind]))
                    self.last_winner=self.sid
    def deliver(self,frame):
        self.ring.append(frame)
        kind,dst,src,L,info=frame
        if kind=='RESULT' or True:
            pass
        self.last_rx=self.sim.now
        if src in (1,2,3):
            self.last_winner=src
        elif kind=='DATA' and dst in (1,2,3):
            self.last_winner=dst
        self.rx_sem=1
        if self.waiting:
            self.waiting=False; self.wait_token=None; self.sim.schedule(self.sim.now,self.prio,self)

def schedule_reboot(sim,st,now,reason=None):
    st.active=False; st.tx_pending=None; st.reset_pending=False; st.ring=[]; st.rx_sem=0
    st.waiting=False; st.wait_token=None; st.trial_timeout_at=None; st.bad_reset_at=None
    st.epoch+=1
    sim.schedule(now+196, st.prio, st, ('reboot',st,reason))

def reboot_node(sim, st, reason):
    # bootloader after reset delay
    # clear app RAM state
    st.active=False; st.tx_pending=None; st.reset_pending=False; st.ring=[]; st.rx_sem=0
    st.status_seen=False; st.confirmed=False; st.last_tx=0; st.repeats=0
    st.trial_timeout_at=None; st.bad_reset_at=None; st.from_forged=False
    st.app_start_time=sim.now
    st.epoch+=1
    trial_pending = (st.trial!=0 and st.pending_slot<=1 and st.pending_slot!=st.active_slot)
    if trial_pending:
        if st.attempts>=3:
            # rollback to active
            st.pending_slot=255; st.trial=0; st.attempts=0
            st.run_slot=st.active_slot
            if st.run_slot==1: st.run_version=2; st.run_counter=2
            elif st.j_image==st.d.wire[4] and st.j_progress>=33792: st.run_version=2; st.run_counter=2
            else: st.run_version=1; st.run_counter=1
            st.is_bad=False
        else:
            # verify pending, increment attempts, boot pending trial
            st.attempts+=1
            st.run_slot=st.pending_slot
            if st.run_slot==1: st.run_version=2; st.run_counter=2
            elif st.j_image==st.d.wire[4] and st.j_progress>=33792: st.run_version=2; st.run_counter=2
            else: st.run_version=1; st.run_counter=1
            st.is_bad = (st.run_slot==0 and st.j_image==st.d.wire[4] and st.j_progress>=33792)
    else:
        # boot active slot not trial
        st.run_slot=st.active_slot
        if st.run_slot==1: st.run_version=2; st.run_counter=2
        elif st.j_image==st.d.wire[4] and st.j_progress>=33792: st.run_version=2; st.run_counter=2
        else: st.run_version=1; st.run_counter=1
        st.is_bad = (st.run_slot==0 and st.j_image==st.d.wire[4] and st.j_progress>=33792)
    if st.is_bad:
        # bad app resets at uptime 3000ms (use observed approx 3.3? use 3000)
        st.bad_reset_at=sim.now+3590
    st.next_hello=sim.now+300
    st.gen=st.main()
    val=next(st.gen)
    if val[0]=='sleep': sim.schedule(sim.now+val[1],st.prio,st)
    elif val[0]=='wait':
        if st.rx_sem>0:
            st.rx_sem-=1; sim.schedule(sim.now,st.prio,st)
        else: sim.reschedule_wait(st,sim.now+val[1])

_orig_step=Sim.step
def step2(self,node):
    if isinstance(node,tuple) and node[0]=='reboot':
        _,st,reason=node
        reboot_node(self,st,reason)
        return
    _orig_step(self,node)
Sim.step=step2
Sim.schedule_reboot=schedule_reboot

def predict(seed: int):
    """Return {station_id: {'role', 'data', 'radio', 'data_interval', 'radio_interval'}}."""
    d = draw(seed)
    sim = Sim(d)
    sim.run()
    roles = {d.a: "A", d.b: "B", d.c: "C"}
    out = {}
    for sid in (1, 2, 3):
        data = sim.counts["DATA_BYTES"][sid]
        n_data = sim.counts["DATA"][sid]
        n_get = sim.counts["GET"][sid]
        n_res = sim.counts["RESULT"][sid]
        radio = data + 16 * n_data + 18 * n_get + 13 * n_res
        out[sid] = {
            "role": roles[sid],
            "data": data,
            "radio": radio,
            "data_interval": (max(0, data - DATA_HALF), data + DATA_HALF),
            "radio_interval": (max(0, radio - RADIO_HALF), radio + RADIO_HALF),
            "frames": n_data, "gets": n_get, "results": n_res,
        }
    return out


def predict_by_role(seed: int):
    p = predict(seed)
    return {v["role"]: v for v in p.values()}


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        seed = int(arg)
        d = draw(seed)
        print(seed, d)
        for sid, v in predict(seed).items():
            print(f"  station {sid} ({v['role']}): DATA {v['data']} {v['data_interval']}  radio {v['radio']} {v['radio_interval']}")
