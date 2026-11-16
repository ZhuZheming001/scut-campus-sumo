"""Bounded, stochastic pedestrian alternatives on the actual SUMO network."""
from collections import defaultdict
import math
from geometry import contains


class RouteChoices:
    def __init__(self,network,points,rings,traci,shortest,rng,population):
        self.points={p['id']:p for p in points};self.traci=traci;self.shortest=shortest;self.rng=rng
        self.edges={e.get('id'):e for e in network.findall('edge')}
        self.bridges={'307102512':'南天桥','354158222':'北天桥'}
        self.cache={};self.loads=defaultdict(int);self.population=population
        centers=[sum(x for x,y in r)/len(r) for r in rings];west=centers.index(min(centers))
        self.zones={}
        for pid,p in self.points.items():
            if 'access' not in p:continue
            matching=[i for i,r in enumerate(rings) if contains((float(p['lon']),float(p['lat'])),r)]
            if matching:self.zones[pid]='west' if matching[0]==west else 'east'
            else:self.zones[pid]='west' if p['label'].startswith(('C','D','生活区')) else 'east'
        self.waypoints=[]
        for eid,edge in self.edges.items():
            if edge.get('function') is not None or eid in self.bridges:continue
            lane=next((l for l in edge.findall('lane') if l.get('allow')=='pedestrian'),None)
            if lane is None:continue
            shape=[list(map(float,v.split(','))) for v in lane.get('shape').split()]
            mid=shape[len(shape)//2]
            self.waypoints.append({'edge_id':eid,'pos':float(lane.get('length'))/2,'xy':mid})

    def native(self,a,b):
        stages=self.traci.simulation.findIntermodalRoute(a['edge_id'],b['edge_id'],departPos=a['pos'],arrivalPos=b['pos'],speed=1.1)
        if not stages:return None
        return {'edges':[e for s in stages for e in s.edges],'length':sum(s.length for s in stages)}

    def via(self,a,b,portal):
        first=self.native(a,portal);last=self.native(portal,b)
        if not first or not last:return None
        if not first['edges'] or not last['edges'] or first['edges'][-1]!=last['edges'][0]:return None
        edges=first['edges'][:-1]+last['edges']
        # Joining routes at a midpoint must traverse that edge continuously.
        # A reversal at the midpoint requires an explicit stage boundary and
        # cannot be represented by simply concatenating normal edge IDs.
        if len(first['edges'])<2 or len(last['edges'])<2:return None
        portal_edge=self.edges[first['edges'][-1]]
        before=self.edges[first['edges'][-2]];after=self.edges[last['edges'][1]]
        endpoints={portal_edge.get('from'),portal_edge.get('to')}
        entry=endpoints & {before.get('from'),before.get('to')}
        exit=endpoints & {after.get('from'),after.get('to')}
        if entry & exit:return None
        if len(set(edges))!=len(edges):return None
        return {'edges':edges,'length':first['length']+last['length']}

    def alternatives(self,origin,destination):
        key=(origin,destination)
        if key in self.cache:return self.cache[key]
        direct=self.shortest(origin,destination);choices=[{**direct,'policy':'shortest'}]
        a=self.points[origin]['access'];b=self.points[destination]['access']
        cross=self.zones[origin]!=self.zones[destination]
        if cross:
            for bridge in self.bridges:
                lane=self.edges[bridge].find('lane');length=float(lane.get('length'))
                portal={'edge_id':bridge,'pos':.5 if self.zones[origin]=='east' else length-.5}
                candidate=self.via(a,b,portal)
                if candidate is None:continue
                if sum(e in self.bridges for e in candidate['edges'])!=1:continue
                if bridge not in candidate['edges']:continue
                if candidate['length']>direct['length']*1.65+80:continue
                choices.append({**candidate,'policy':'via_'+bridge})
        elif direct['length']>250:
            pa,pb=self.points[origin]['xy'],self.points[destination]['xy'];mid=[(x+y)/2 for x,y in zip(pa,pb)]
            ranked=sorted(self.waypoints,key=lambda p:math.dist(p['xy'],mid))
            tested=0
            for portal in ranked:
                if portal['edge_id'] in direct['edges']:continue
                if math.dist(portal['xy'],mid)>max(120,direct['length']*.35):break
                candidate=self.via(a,b,portal);tested+=1
                if candidate and candidate['length']<=direct['length']*1.28+25 and not any(e in self.bridges for e in candidate['edges']):
                    choices.append({**candidate,'policy':'nearby_alternative'})
                if tested>=3:break
        unique={tuple(c['edges']):c for c in choices}
        self.cache[key]=list(unique.values())
        return self.cache[key]

    def choose(self,origin,destination,agent,time,limit_length=None):
        choices=self.alternatives(origin,destination)
        if limit_length is not None:
            limited=[c for c in choices if c['length']<=limit_length]
            if limited:choices=limited
        minimum=min(c['length'] for c in choices);weights=[];bucket=max(0,int(time//900))
        for c in choices:
            bridge=next((e for e in c['edges'] if e in self.bridges),None)
            preference=-.25 if bridge and bridge==agent.get('preferred_bridge') else 0
            load=self.loads[(bridge,bucket)]/max(20,self.population*.03) if bridge else 0
            cost=4*(c['length']/max(1,minimum)-1)+preference+.6*load
            weights.append(math.exp(-cost))
        selected=self.rng.choices(choices,weights=weights,k=1)[0]
        bridge=next((e for e in selected['edges'] if e in self.bridges),None)
        if bridge:self.loads[(bridge,bucket)]+=1
        return {**selected,'bridge':bridge}
