"""Small bounded PNG validator for demo product thumbnails; standard library only."""
import base64
import binascii
import struct
import zlib

MAX_PNG = 700_000
MAX_SIDE = 384
SIGNATURE = b"\x89PNG\r\n\x1a\n"

def chunk(kind, data):
    return struct.pack(">I",len(data))+kind+data+struct.pack(">I",binascii.crc32(kind+data)&0xffffffff)

def normalize_png(encoded):
    """Accept non-interlaced RGB/RGBA 8-bit PNG; strip metadata, reject trailing data."""
    if not isinstance(encoded,str) or len(encoded)>((MAX_PNG+2)//3)*4:
        raise ValueError("Photo PNG trop volumineuse.")
    try:
        raw=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error) as exc:
        raise ValueError("Encodage photo invalide.") from exc
    if len(raw)>MAX_PNG or not raw.startswith(SIGNATURE):
        raise ValueError("Photo PNG invalide.")
    off=8; header=None; parts=[]; ended=False
    while off<len(raw):
        if off+12>len(raw):
            raise ValueError("PNG tronqué.")
        n=struct.unpack_from(">I",raw,off)[0];kind=raw[off+4:off+8]
        end=off+12+n
        if n>MAX_PNG or end>len(raw):
            raise ValueError("PNG tronqué.")
        data=raw[off+8:off+8+n]
        if (binascii.crc32(kind+data)&0xffffffff)!=struct.unpack_from(">I",raw,end-4)[0]:
            raise ValueError("CRC PNG invalide.")
        if header is None:
            if kind!=b"IHDR" or n!=13:
                raise ValueError("En-tête PNG invalide.")
            w,h,depth,color,comp,filt,interlace=struct.unpack(">IIBBBBB",data)
            if not (1<=w<=MAX_SIDE and 1<=h<=MAX_SIDE and depth==8 and color in (2,6) and comp==filt==interlace==0):
                raise ValueError("PNG RGB/RGBA non entrelacé, 384 pixels maximum.")
            header=data
        elif kind==b"IHDR":
            raise ValueError("En-tête PNG dupliqué.")
        elif kind==b"IDAT":
            parts.append(data)
        elif kind==b"IEND":
            if n or end!=len(raw) or not parts:
                raise ValueError("Fin PNG invalide.")
            ended=True;break
        elif not (kind[0]&32): # critical chunks other than IHDR/IDAT/IEND
            if kind!=b"PLTE":
                raise ValueError("Chunk PNG non pris en charge.")
        off=end
    if not ended:
        raise ValueError("PNG incomplet.")
    stride=w*(3 if color==2 else 4)+1
    expected=stride*h
    try:
        d=zlib.decompressobj()
        pixels=d.decompress(b"".join(parts),expected+1)
    except zlib.error as exc:
        raise ValueError("Pixels PNG invalides.") from exc
    if len(pixels)!=expected or not d.eof or d.unused_data or d.unconsumed_tail or any(pixels[i]>4 for i in range(0,expected,stride)):
        raise ValueError("Pixels PNG invalides ou trop volumineux.")
    return SIGNATURE+chunk(b"IHDR",header)+chunk(b"IDAT",zlib.compress(pixels))+chunk(b"IEND",b"")
