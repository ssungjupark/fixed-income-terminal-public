from datetime import timedelta
CLOSED=set()
def business_gap(start,end,market):
    day=start
    count=0
    while day<end:
        day+=timedelta(days=1)
        if day.weekday()<5 and day.isoformat() not in CLOSED:count+=1
    return count
