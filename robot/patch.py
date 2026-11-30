"""READ-ONLY: Dobermann VOD-ovi kreirani danas (upload s kamere)."""
import os, json
import robot as R
s,d=R.api('GET','/events?limit=100&sort=-createdAt&status=vod')
for e in d.get('data',[]):
    a=e['attributes']
    if a.get('createdAt','')<'2026-11-30': continue
    sy=(a.get('system') or {}); 
    print('VOD',e['id'],a.get('createdAt'),a.get('startDateTime'),a.get('endDateTime'),(sy.get('id') if isinstance(sy,dict) else sy),a.get('clubId'),'|',a.get('name'))
