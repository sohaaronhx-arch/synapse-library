"""Small, replaceable bilingual grammar and fixed concept vocabulary."""
import math
import re
import unicodedata


def norm(s):
    return ' '.join(unicodedata.normalize('NFKC', s).casefold().split())


WORDS = {
    'color': '颜色 色彩 顏色 色澤 colour color hue shade',
    'material': '材质 材料 材質 material composition',
    'location': '位置 地点 地點 所在地 location place whereabouts',
    'owner': '主人 所有者 归属 擁有者 owner keeper',
    'state': '状态 狀態 情况 状况 state status',
    'mass': '质量 重量 質量 mass weight',
    'seat': '座位 seat',
    'result': '结果 結果 result product',
    'finish': '表面处理 finish',
    'label': '标签 標籤 label',
    'route': '路径 路線 路线 route path',
    'capacity': '容量 capacity',
    'temperature': '温度 溫度 temperature',
    'code': '编号 編號 代码 code id',
    'language': '语言 語言 language',
}
P = {s: k for k, words in WORDS.items() for s in words.split()}
# Example host catalogue. Extend or bypass it using explicit IDs.
ALIAS = {
    '青瓷碗': 'celadon bowl', '瓷青碗': 'celadon bowl', '银杯': 'silver cup',
    '銀杯': 'silver cup', '灯笼': 'lantern', '燈籠': 'lantern', '花灯': 'lantern',
    '松木盒': 'pine box', '松木盒盖': 'pine box cover', '松木盒蓋': 'pine box cover',
    '笛子': 'flute', '竹笛': 'flute', '风筝': 'kite',
    '纸鹤': 'paper crane', '紙鶴': 'paper crane', '蓝书包': 'blue bag',
    '車票': 'ticket', '车票': 'ticket', '符石': 'rune', '北塔': 'north tower',
    '南塔': 'south tower', '夜间': 'night', '夜間': 'night', '白天': 'day',
    '日间': 'day', '雨天': 'rain', '晴天': 'sun', '手册': 'manual',
    '藍書包': 'blue bag', '小灯笼': 'small lantern', '门禁': 'gate',
}
# Curated concept neighbours for recall only, never used as identity substitutions.
NEAR = {'vessel': 'silver cup', 'beaker': 'silver cup', '灯具': 'lantern',
        'lamp': 'lantern', 'wind instrument': 'flute', 'storage box': 'pine box',
        '方位': 'location', '重多少': 'mass', 'where': 'location', 'made of': 'material'}


def canonical(e, p, cond='', kind='fact'):
    e, p, cond = map(norm, (e, p, cond))
    if kind != 'fact':
        return e, p, cond
    return e, P.get(p, p), ALIAS.get(cond, cond) if cond in ('白天','夜间','夜間','日间','雨天','晴天') else cond


def tokens(s,*,fts=False):
    # Pin CJK Extension I for text discovery on pre-Unicode 15.1 hosts.
    # Keep the established token stream for evidence signatures and vectors.
    pattern=(r'[\u3400-\u9fff]+|(?:[^\W_]|[\U0002ebf0-\U0002ee5d])+' if fts
             else r'[\u3400-\u9fff]+|[^\W_]+')
    for word in re.findall(pattern, re.sub(
            r'([\u3400-\u9fff]+)', r' \1 ', norm(s))):
        if '\u3400' <= word[0] <= '\u9fff':
            yield from word
            yield from (word[i:i+2] for i in range(len(word)-1))
            if len(word) > 2:
                yield word
        else:
            yield word


def vector(e, p, cond='', v=''):
    # Explicit sparse concept vectors with a lexical residual. No learned embedding.
    x = {}
    for name, val, weight in [('e', e, 5.), ('p', p, 2.), ('c', cond, 1.5), ('v', v, .45)]:
        if not val:
            continue
        val = norm(val)
        mapped = P.get(val, val) if name == 'p' else ALIAS.get(val, val)
        mapped = NEAR.get(mapped, mapped)
        x[name + ':' + mapped] = weight
        for w in set(tokens(mapped)):
            x['w:' + w] = .55
    length = math.sqrt(sum(v*v for v in x.values()))
    return {k: v/length for k, v in x.items()}


def parse(text, focus=None):
    """No guessing on unsupported clauses. Focus is an explicit host-controlled entity."""
    if not isinstance(text, str) or len(text) > 300:
        return None
    q = norm(text).rstrip('?.!。').strip()
    q = q.replace('什麼', '什么').replace('嗎','吗').replace('哪裡','哪里').replace('誰','谁')
    if re.search(r'假设|假設|如果|而是|若|可能|除了|改为|不要|撤回|更正|不是说|还是|或者|以及|[;&?]|'
                 r'\b(if|assume|unless|perhaps|either|or|and|except|ignore|instead|maybe)\b', q):
        return None
    q = re.sub(r'^(?:请问|告诉我|查一下|please tell me )', '', q).strip()
    t, cond, src = None, '', None
    for _ in range(3):
        match = re.match(r'^(?:在|at |t=)(\d{1,15})[时刻]*[, ]+\s*', q)
        if match and t is None:
            t, q = int(match[1]), q[match.end():]
            continue
        match = re.match(r'^(夜間|夜间|白天|日间|晴天|雨天|at night|by day|in rain|in sun)[, ]+\s*', q)
        if match and not cond:
            cond = match[1].split()[-1]
            cond, q = ALIAS.get(cond, cond), q[match.end():]
            continue
        match = re.match(r'^(?:根据|according to )([a-z0-9_-]+),\s*', q)
        if match and not src:
            src, q = match[1], q[match.end():]
            continue
        break
    if ',' in q:
        return None
    target, neg, e, p = None, False, None, None
    m = re.fullmatch(r'(.+?)的([^的是]+?)(是不是|是否不是|是否是|是否为|不是|是)(.+?)(?:吗)?', q)
    if m and m[4] not in ('什么', '多少', '哪儿', '哪里', '谁'):
        e, p, target, neg = m[1], m[2], m[4], m[3] in ('不是', '是否不是')
        if (not norm(text).endswith(('?', '吗', '吗?')) and m[3] not in ('是不是', '是否不是', '是否是', '是否为')):
            return None
    elif (m := re.fullmatch(r"is (?:the )?(.+?)['’]s (\w+) (not )?(.+)", q)):
        e, p, target, neg = m[1], m[2], m[4], bool(m[3])
    elif (m := re.fullmatch(r'which (\w+) does (?:the )?(.+) have', q)):
        p, e = m.groups()
    elif (m := re.fullmatch(r'(.+?)的([^的]+?)(?:是什么|是多少|是哪里|是谁|呢)?', q)):
        e, p = m.groups()
    elif (m := re.fullmatch(r'(.+?)(?:是用什么做成的|是什么做的|用什么制成)', q)):
        e, p = m[1], '材料'
    elif (m := re.fullmatch(r'(.+?)(?:在哪里|在哪儿|放在哪|在哪|放在哪里|放哪了)', q)):
        e, p = m[1], '位置'
    elif (m := re.fullmatch(r'(?:where is|where can i find) (?:the )?(.+)', q)):
        e, p = m[1], 'location'
    elif (m := re.fullmatch(r'what is (?:the )?(.+) made of', q)):
        e, p = m[1], 'material'
    elif (m := re.fullmatch(r"(?:what is |what's |show me )?(?:the )?(.+?)['’]s (\w+)", q)):
        e, p = m.groups()
    elif (m := re.fullmatch(r"(?:what is |what's |show me )?(?:the )?(\w+) of (?:the )?(.+)", q)):
        p, e = m.groups()
    elif (m := re.fullmatch(r'what (\w+) is (?:the )?(.+)', q)):
        p, e = m.groups()
    elif (m := re.fullmatch(r'(?:那|那么|what about (?:its |the )?)(\w+?)(?:呢)?', q)):
        e, p = 'it', m[1]
    if not e or p not in P or re.search(r"不|并非|也许|否|\b(no|not|never)\b", e):
        return None
    if target and re.search(r'不|没|什么|哪里|谁|\b(?:no|not|never)\b', target):
        return None
    if e in ('它', '它们', 'it', 'its', 'this', 'that'):
        e = focus
    if not e:
        return None
    return dict(e=ALIAS.get(e, e), p=P[p], raw_e=e, raw_p=p, cond=cond, t=t,
                source=src, target=target, neg=neg)

COLOURS = {
    word: c for c, words in {
        'red':'red 红 红色 紅 紅色', 'white':'white 白色 白', 'amber':'amber 琥珀 琥珀色',
        'blue':'blue 蓝色 藍色 蓝 藍', 'green':'green 绿色 綠色', 'gold':'gold 金色',
        'purple':'purple 紫色', 'black':'black 黑色 黑', 'pink':'pink 粉色 粉红色',
        'yellow':'yellow 黄色 黃色', 'grey':'grey gray 灰色'
    }.items() for word in words.split()
}

