#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Print the byte offset of the root memory node's reg in a DTB.
import struct,sys
b=open(sys.argv[1],'rb').read(); o,so=struct.unpack('>II',b[8:16]); path=[]; hit=[]
while True:
    t,=struct.unpack('>I',b[o:o+4]); o+=4
    if t==1:
        e=b.index(b'\0',o); path.append(b[o:e].decode()); o=(e+4)&~3
    elif t==2: path.pop()
    elif t==3:
        l,n=struct.unpack('>II',b[o:o+8]); o+=8
        name=b[so+n:b.index(b'\0',so+n)]
        if len(path)==2 and path[1].split('@')[0]=='memory' and name==b'reg': hit.append((o,l))
        o=(o+l+3)&~3
    elif t==9: break
assert len(hit)==1 and hit[0][1]==128, hit
print(hit[0][0])
