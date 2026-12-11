"""Validated, portable mixer state. User input is never an FFmpeg expression."""
import math
import re

def number(value, low, high, name):
    if isinstance(value, bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name}超出有效范围 ({low}–{high})。")
    return round(float(value), 3)

def segment(obj):
    if not isinstance(obj,dict):
        raise ValueError("片段设置格式无效。")
    specs = {"speed":(.5,2), "pitch":(-6,6), "lead":(0,3), "tail":(0,3), "denoise":(0,1)}
    return {k:number(obj[k],*bounds,k) for k,bounds in specs.items() if k in obj}

def tracks(obj):
    if not isinstance(obj,dict):
        raise ValueError("声轨设置格式无效。")
    out={}
    for k in ("narration","dialogue","ambience","music"):
        if k not in obj: continue
        row=obj[k]
        if not isinstance(row,dict): raise ValueError("声轨设置格式无效。")
        item={}
        if "gain" in row: item["gain"]=number(row["gain"],-60,6,"声轨增益")
        for prop in ("muted","solo"):
            if prop in row:
                if not isinstance(row[prop],bool): raise ValueError("声轨开关格式无效。")
                item[prop]=row[prop]
        if k in ("ambience","music") and row.get("clip"):
            if not isinstance(row["clip"],str) or not re.fullmatch("[a-f0-9]{32}",row["clip"]): raise ValueError("声轨文件编号无效。")
            item["clip"]=row["clip"]
            name=row.get("name","本地录音")
            if not isinstance(name,str) or len(name)>500: raise ValueError("声轨文件名无效。")
            item["name"]=name
        out[k]=item
    return out

def gain(tracks,key):
    row=tracks.get(key,{})
    if row.get("muted") or (any(x.get("solo") for k,x in tracks.items() if k in ("narration","dialogue") or x.get("clip")) and not row.get("solo")):
        return -120
    return row.get("gain",-16 if key in ("music","ambience") else 0)
