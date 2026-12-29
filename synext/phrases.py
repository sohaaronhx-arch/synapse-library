"""Composable surface forms. No fuzzy entity lookup and no removal of arbitrary clauses."""
import re

EXTRA=[
 ('owner',r'(?:who|whom) # belongs to'),
 ('owner',r'to whom does # belong'),
 ('location',r'whereabouts is #'),
 ('location',r'#(?:放|存放|摆放|存放于)?在(?:什么|什麼)(?:地方|位置)(?:呢|呀|啊)?'),
 ('color',r'#(?:涂的|漆的|塗的)(?:是|为|為)?(?:什么|什麼|哪种|哪種)(?:颜色|顏色|色)(?:呢|啊|呀)?'),
 ('color',r'what colou?r was used (?:for|on) #'),
 ('prop',r'(?:what about|what is|what\'s|tell me) (?P<entity>its) (?P<prop>[a-z]+)'),

 ('color',r'the (?:tint|hue|shade|colou?r) of #'),
 ('color',r'what (?:colou?r|hue|shade) (?:would you assign to|would you use to describe) #'),
 ('color',r'(?:what|which) (?:colou?r|hue|shade) # is'),
 ('color',r'which (?:colou?r|hue|shade) (?:best )?describes #'),
 ('color',r'how is # colou?red'),
 ('color',r'#(?:看上去|看起来|呈现的|呈現的)?(?:是|为|為)?(?:哪种|哪種|哪一種|哪一种|什么|什麼)(?:颜色|顏色|色调|色調|色系|色)(?:呢|呀|啊|吗|嗎)?'),
 ('color',r'#(?:呈|显示为|顯示為)(?:什么|什麼|哪种|哪種)(?:颜色|顏色|色)'),
 ('color',r'#的(?:颜色|顏色|色彩|色泽|色澤)(?:是|为|為)?(?:什么|什麼|哪种|哪種)?(?:呢|呀|啊|吗|嗎)?'),
 ('prop',r'(?:what is|what\'s|tell me|what about) #(?:\'s|’s) (?P<prop>[a-z]+)'),
 ('prop',r'(?:the )?(?P<prop>[a-z]+) of #'),
 ('prop',r'#的(?P<prop>[\u3400-\u9fff]{1,6})(?:呢|是啥|是多少|是什麼|是什么|吗|嗎)?'),
 ('location',r'where # is(?: located| kept| stored)?'),
 ('location',r'where (?:is|can i locate) #(?: kept| stored| placed)?'),
 ('location',r'#(?:现放在|放在|摆在|存放在|存放于|位于|位於|在)(?:哪里|哪裡|何处|何處|哪儿|哪兒|哪)(?:呢|呀|吗|嗎)?'),
 ('material',r'what material is # made (?:from|of)'),
 ('material',r'what # is made (?:of|from)'),
 ('material',r'#(?:由什么|是用什么材料|是以什么材料|用什么)(?:制成|製成|做成)(?:的|的呢)?'),
 ('owner',r'who does # belong to'),
 ('owner',r'who is the owner of #'),
 ('owner',r'#(?:归谁所有|归谁|的所有者是谁|的主人是誰|屬於誰)'),
 ('mass',r'(?:how heavy is|what is the weight of) #'),
 ('mass',r'#(?:多重|的重量有多少)'),
 ('in|p9',r'(?:what|which node) (?:feeds|is upstream of) #'),
 ('out|p9',r'(?:what|which node) does # feed'),
 ('in|p9',r'#(?:的上游节点是哪个|从哪个节点接收|的上游节点是谁|的上游是哪个节点)'),
 ('out|p9',r'#(?:的下游节点是哪个|流向哪个节点|的下游节点是谁|的下游是哪个节点)'),
 ('color',r'is the colou?r of # (?P<neg>not )?(?P<target>[a-z]+)'),
 ('color',r'#的(?:颜色|顏色)(?:是否)?(?P<neg>不)?(?:是|为|為)(?P<target>[\u3400-\u9fff]{1,4})(?:吗|嗎)')]
WRAP=re.compile(r'^(?:(?:would you mind (?:telling me|saying)|i(?: would|[’\']d) like to know|i was wondering|can you tell me|could you (?:please )?(?:tell me|say)|do you know|please tell me|please give me|please|tell me)[, ]+|(?:我想|想|能不能|能否|可否|可以|麻烦你|請|请)?(?:打听|打聽|了解|查询|查|问|問|告诉我|告訴我|确认|确认一下|查证|说说|說說|知道)(?:一下|下)?[, ]*)')
TAIL_TIME=re.compile(r' (?:at tick |t=)([0-9]{1,12})$')
TAIL_COND=re.compile(r' (in winter|in summer|during winter|during summer|in spring|in autumn|at night|during the day|in the rain|in daylight|in sunlight)$')
def unwrap(s):
    return WRAP.sub('',s,count=1)

