"""Property-specific comparison keys. Stored original strings are never overwritten."""
import re
from fractions import Fraction
from .terms import norm,COLOURS

SCHEMA='values/1'
VOCAB={
    'color':COLOURS,
    'material':{w:k for k,words in {
        'steel':'钢 鋼 钢材 steel', 'ceramic':'陶瓷 ceramic', 'bamboo':'竹 竹材 bamboo',
        'silver':'银 銀 silver','copper':'铜 銅 copper','glass':'玻璃 glass',
        'aluminium':'铝 鋁 aluminium aluminum'
    }.items() for w in words.split()}
}
MASS={'kg':1000,'公斤':1000,'千克':1000,'g':1,'克':1,'mg':Fraction(1,1000),'毫克':Fraction(1,1000)}


def key(p,v,kind='fact'):
    if kind=='fact':
        w=norm(v)
        if p in VOCAB and w in VOCAB[p]:
            return (p,VOCAB[p][w])
        if p=='mass':
            m=re.fullmatch(r'([0-9]{1,18}(?:\.[0-9]{1,12})?) *(kg|g|mg|公斤|千克|毫克|克)',w)
            if m:
                return ('mass.g',str(Fraction(m[1])*MASS[m[2]]))
    return ('literal',v)


def compare(p,v,target,neg):
    a,b=key(p,v),key(p,target)
    if a==b:
        return not neg
    if a[0]==b[0] and a[0]!='literal':
        return neg
    return None
