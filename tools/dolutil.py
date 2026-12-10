import struct
def load(path):
    f=open(path,"rb"); h=f.read(0x440); dol_off=struct.unpack(">I",h[0x420:0x424])[0]
    f.seek(dol_off); d=f.read(0x100)
    offs=struct.unpack(">18I",d[0:72]); addrs=struct.unpack(">18I",d[72:144]); sizes=struct.unpack(">18I",d[144:216])
    secs=[]
    for i in range(18):
        if sizes[i]:
            f.seek(dol_off+offs[i]); secs.append((i,addrs[i],f.read(sizes[i]),dol_off+offs[i]))
    return dol_off,secs

def disasm_all(secs, md, maxsec=6):
    out=[]
    for i,addr,data,fo in secs:
        if i>maxsec: continue
        for o in range(0,len(data),4):
            r=list(md.disasm(data[o:o+4],addr+o))
            out.append((addr+o, r[0].mnemonic if r else ".word", r[0].op_str if r else data[o:o+4].hex()))
    return out
