"""Arrival-dependent empirical queue profile; not measured campus capacity."""
def dining_dwell(arrival, meal, eating_seconds, key):
    minute=(arrival%86400)/60
    peak=12*60 if meal=='lunch' else 17*60+20
    relative=minute-peak
    low,high=(0,3) if relative<0 else (3,8) if relative<15 else (6,12) if relative<30 else (4,10) if relative<40 else (2,5)
    fraction=((key*7919+int(arrival))%997)/997
    return round(eating_seconds+60*(low+(high-low)*fraction))
