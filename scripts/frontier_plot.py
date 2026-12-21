"""Prepare the lower convex envelope and the feasible mixture at the same cap."""

from fractions import Fraction as F
from itertools import pairwise
import gzip
import json


def paths(root, days):
    """Compact arrays for drawing. Verify every source price separately."""
    studies = {d["date"]:d for d in days if 9*d["forced"]==d["refCount"]>d["count"]}
    with gzip.open(root/"frontier/certificates.json.gz", "rt", encoding="ascii") as src:
        cases = json.load(src)
    if len(studies)!=20 or [c["date"] for c in cases]!=list(studies):
        raise ValueError("frontier cohort mismatch")
    curves = {}
    for item in cases:
        day = studies[item["date"]]
        knots = [(F(k["b"]), F(k["overrun"])*1_000_000) for k in item["knots"]]
        if len(knots)<2 or len(item["duals"])!=len(knots)-1:
            raise ValueError("missing frontier segment")
        start, stop = knots[0],knots[-1]
        if (start[0]!=day["count"] or stop[0]!=day["refCount"]
            or float(start[1]) > day["sum"]+1e-9 or abs(float(stop[1])-day["refSum"])>1e-9):
            raise ValueError("bad comparison at frontier endpoints")
        last = None
        for (a,x),(b,y) in pairwise(knots):
            if not (a<b and x>y>0):
                raise ValueError("frontier order")
            slope=(y-x)/(b-a)
            if last is not None and slope<=last:
                raise ValueError("frontier must have increasing slopes")
            last=slope
        curves[day["date"]] = [[float(q),float(x)] for q,x in knots]
    return curves


def figure(data):
    """Price the original mixture and the certified curve on the focal date."""
    day = "2026-11-08"
    points = data["curves"][day]
    record = next(d for d in data["days"] if d["date"]==day)
    start,stop = record["count"], record["refCount"]
    old,new = record["sum"], record["refSum"]
    q = (start+stop)/2
    a,b = next((p,r) for p,r in pairwise(points) if p[0]<=q<=r[0])
    best = a[1]+(b[1]-a[1])*(q-a[0])/(b[0]-a[0])
    mixed = (old+new)/2
    if not (start==18 and stop==99 and 16<new<best<mixed<points[0][1]<old<19.7):
        raise ValueError("changed focal comparison")
    ink,sub,green,red="#132f31","#405f60","#00695e","#a33920"
    out=[
        '<svg xmlns="http://www.w3.org/2000/svg" role="img" viewBox="0 0 1000 390" aria-labelledby="ttl desc">',
        '<title id="ttl">A third lottery beats the simple mix on November 8</title>',
        f'<desc id="desc">At {q:g} expected breaches per 3,270 the original mixture costs {mixed:.2f} and the optimum costs {best:.2f} millionths of half-Brier per miss.</desc>',
        '<rect width="1000" height="390" fill="white"/>',
        '<g font-family="Arial, Helvetica, sans-serif">',
    ]

    def text(x,y,s,*,size=19,color=ink,bold=False,anchor="start"):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{700 if bold else 400}" text-anchor="{anchor}">{s}</text>')

    def sx(x):
        return 52+568*(x-start)/(stop-start)

    def sy(y):
        return 316-(y-16)*74

    def line(x0,y0,x1,y1,c="#c3d3cf",w=1,pattern="none"):
        out.append(f'<path d="M{x0:.3f} {y0:.3f}L{x1:.3f} {y1:.3f}" stroke="{c}" stroke-width="{w}" stroke-dasharray="{pattern}"/>')

    text(8,26,"Expected overrun per miss",size=22,bold=True)
    text(625,26,"millionths of half-Brier",color=sub,anchor="end")
    for v in range(16,20):
        text(40,sy(v)+6,str(v),anchor="end",color=sub)
        line(sx(start),sy(v),sx(stop),sy(v))
    path=" ".join(("M" if j==0 else "L")+f"{sx(x):.4f} {sy(y):.4f}" for j,(x,y) in enumerate(points))
    out.append(f'<path d="{path} L{sx(start)} {sy(old)}Z" fill="#c3ebd6" fill-opacity=".77"/>')
    line(sx(start),sy(old),sx(stop),sy(new),red,3.5,"9 6")
    out.append(f'<path d="{path}" stroke="{green}" fill="none" stroke-width="4" stroke-linejoin="round"/>')
    line(sx(q),sy(16),sx(q),sy(mixed),sub,1.5,"3 5")
    line(sx(q),sy(best),sx(q),sy(mixed),ink,2.5)
    for value,color in ((best,green),(mixed,red)):
        out.append(f'<circle cx="{sx(q)}" cy="{sy(value)}" r="7" fill="{color}" stroke="white" stroke-width="2"/>')
    text(56,sy(old)-12,f"{old:.2f}",color=red,bold=True)
    text(54,sy(points[0][1])+32,f"{points[0][1]:.2f}",color=green,bold=True)
    text(sx(q)+16,sy(mixed)-5,"Original mix",color=red,bold=True)
    text(sx(q)-15,sy(best)+27,"Minimum",color=green,bold=True,anchor="end")
    for x in (start,36,q,81,stop):
        text(sx(x),342,f"{x:g}",color=sub,anchor="middle",bold=(x==q))
    text(335,379,"Expected breaches per 3,270 draws",bold=True,anchor="middle")
    out.append('<rect x="670" y="7" width="323" height="376" fill="#f1f6f2" rx="5"/>')
    text(694,47,f"At {q:g} breaches",size=24,bold=True)
    text(694,78,"Same probability in each law",size=19,color=sub)
    text(694,118,"Half A and half B",color=red,bold=True)
    text(694,164,f"{mixed:.2f}",color=red,size=43)
    text(694,207,"Certified minimum",color=green,bold=True)
    text(694,254,f"{best:.2f}",color=green,size=43)
    line(694,277,963,277,sub)
    text(694,319,f"{100*(1-best/mixed):.2f}% lower",color=green,bold=True,size=29)
    text(694,354,"with the same stall odds",color=sub)
    return "\n".join([*out,"</g></svg>",""])
