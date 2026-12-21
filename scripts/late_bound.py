"""Full prefix table and direct squared losses, independent of the native ring."""

from scripts.ticket_bound import CAP, DEN, GRID, LEVELS, PPM, _integers


def excess(a,b,k,labels):
    """Return realized or worst-compatible charge in exact integer units."""
    total=0
    for before,after,outcome in zip(a,b,labels,strict=True):
        p=[x*LEVELS for x in before]
        q=[(LEVELS-k)*x+k*y for x,y in zip(before,after,strict=True)]
        d=[(v-DEN)**2-(u-DEN)**2 for u,v in zip(p,q,strict=True)]
        # d[c] is the change in the squared error of component c if c is hit.
        # Add the change of the two other (missed) components for each class.
        shift=[v*v-u*u for u,v in zip(p,q,strict=True)]
        offset=sum(shift)
        if outcome<0:
            total+=offset+max(v-u for u,v in zip(shift,d,strict=True))
        else:
            total+=offset+d[outcome]-shift[outcome]
    return total


def append(table,j,charge):
    """Exactly h predecessors. Table row p uses starts in [0,p)."""
    omit=table[j]
    take=table[max(0,j-4)]
    row=list(omit)
    for h,price in enumerate(take[:8],1):
        if len(row)==h:
            row.append(price+charge)
        else:
            row[h]=max(row[h],price+charge)
    table.append(tuple(row))


def check(base,target,observed,levels,floor_ppm,delay):
    """Compute all exact cardinalities through each decision.

    Rebuild pending rows each step. Store a price only once its last possible
    settlement, including explicit unknowns, has arrived.
    """
    if type(delay) is not int or not 0<=delay<=4 or type(floor_ppm) is not int or not 0<=floor_ppm<=99:
        raise ValueError("invalid floor or delay")
    if type(base) is not list or not base:
        raise ValueError("no data")
    n=len(base)
    if (not _integers(levels,n,LEVELS) or type(observed) is not list or len(observed)!=n+3
            or not all(type(y) is int and -1<=y<=2 for y in observed)):
        raise ValueError("invalid decisions or class tape")
    for values in (base,target):
        if type(values) is not list or len(values)!=n or any(
            type(row) is not list or len(row)!=4 or any(not _integers(p,3,GRID) or sum(p)!=GRID for p in row)
            for row in values):
            raise ValueError("invalid input forecast")
    pad=floor_ppm*PPM
    table=[(0,)]
    pairs=[]
    for i,k in enumerate(levels):
        through=i-2-delay
        # A predecessor j may be included iff j<=i-5. Reveal only slots due.
        for j in range(len(table)-1,i-4):
            current=[observed[t] if t<=through else -1 for t in range(j,j+4)]
            append(table,j,excess(base[j],target[j],levels[j],current))
        settled=max(x+(8-h)*pad for h,x in enumerate(table[-1]))
        reserved=settled+excess(base[i],target[i],k,[-1]*4)
        if reserved>CAP:
            raise ValueError(f"overdraw at {i}")
        if k<LEVELS and settled+excess(base[i],target[i],k+1,[-1]*4)<=CAP:
            raise ValueError(f"unspent capacity at {i}")
        pairs.append((settled,reserved))
        # Keep only rows that cannot change on subsequent disclosures.
        del table[max(0,through-2)+1:]
    return pairs
