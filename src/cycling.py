"""Native SUMO bicycle rides on existing permitted roads, with walking access."""
import math
from geometry import project_on_shape


class Cycling:
    def __init__(self,network,points,traci,rng):
        self.traci=traci;self.rng=rng;self.points={p['id']:p for p in points};self.cache={};self.walk_cache={}
        self.edges={e.get('id'):e for e in network.findall('edge')};candidates=[]
        for eid,edge in self.edges.items():
            if edge.get('function') is not None:continue
            pedestrian=[];bicycle=[]
            for lane in edge.findall('lane'):
                allow=lane.get('allow','').split();deny=lane.get('disallow','').split()
                if ('pedestrian' in allow or not allow) and 'pedestrian' not in deny:pedestrian.append(lane)
                if ('bicycle' in allow or not allow) and 'bicycle' not in deny:bicycle.append(lane)
            if pedestrian and bicycle:
                lane=pedestrian[0];shape=[list(map(float,v.split(','))) for v in lane.get('shape').split()]
                candidates.append((eid,float(lane.get('length')),shape))
        self.parking={}
        for pid,p in self.points.items():
            if 'access' not in p:continue
            ordered=[]
            for eid,length,shape in candidates:
                dist,pos,q=project_on_shape(p['xy'],shape)
                geom=sum(math.dist(a,b) for a,b in zip(shape,shape[1:]))
                if length<4:continue
                ordered.append({'edge':eid,'pos':max(2,min(length-2,pos*length/geom)),'offset':dist,'xy':q})
            self.parking[pid]=sorted(ordered,key=lambda x:x['offset'])[:4]

    def walk(self,a,b):
        key=(a['edge_id'],round(a['pos'],3),b['edge_id'],round(b['pos'],3))
        if key not in self.walk_cache:
            stages=self.traci.simulation.findIntermodalRoute(a['edge_id'],b['edge_id'],departPos=a['pos'],arrivalPos=b['pos'],speed=1.1)
            self.walk_cache[key]=None if not stages else {'edges':[e for s in stages for e in s.edges],'length':sum(s.length for s in stages)}
        return self.walk_cache[key]

    def offer(self,agent,origin,destination,walking_length):
        if agent['bicycle_access']=='none' or walking_length<250:return None
        if agent['bicycle_access']=='private' and agent['bike_location']!=origin:return None
        if self.rng.random()>.8:return None
        key=(origin,destination)
        if key not in self.cache:
            choices=[]
            for a in self.parking[origin]:
                for b in self.parking[destination]:
                    if a['edge']==b['edge'] and b['pos']<=a['pos']+2:continue
                    ride=self.traci.simulation.findRoute(a['edge'],b['edge'],vType='study_bicycle')
                    if not ride.edges:continue
                    first=self.walk(self.points[origin]['access'],{'edge_id':a['edge'],'pos':a['pos']})
                    last=self.walk({'edge_id':b['edge'],'pos':b['pos']},self.points[destination]['access'])
                    if not first or not last:continue
                    length=max(0,ride.length-a['pos']-(float(self.edges[b['edge']].find('lane').get('length'))-b['pos']))
                    estimate=(first['length']+last['length'])/1.1+length/3.5+30
                    choices.append({'start':a,'end':b,'first':first,'last':last,'ride_edges':list(ride.edges),
                                    'ride_length':length,'estimated_seconds':estimate})
            self.cache[key]=min(choices,key=lambda c:c['estimated_seconds']) if choices else None
        selected=self.cache[key]
        if not selected:return None
        estimate=(selected['first']['length']+selected['last']['length'])/agent['speed']+selected['ride_length']/3.5+30
        if estimate>=walking_length/agent['speed']*.95:return None
        if agent['bicycle_access']=='private':agent['bike_location']=destination
        return {**selected,'estimated_seconds':estimate,'asset':'private_'+agent['id'] if agent['bicycle_access']=='private' else 'shared_pool'}
