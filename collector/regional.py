"""IPO updates, state groups, transfers, scientific financing, financial procurement.
Local landing pages only represent the set of links visible in that section.
"""
from .base import (ROOT, WORK, START, TODAY, clean, now, status, check, digest, get_json,
                   grab, soup, read, write, brief, CN)
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import re
import json
from urllib.parse import urlencode,urljoin,urlsplit

SEEDS=read(ROOT/'collector/baseline.json')
SSE='https://www.sse.com.cn/listing/renewal/ipo/'
SZSE='https://www.szse.cn/listing/projectdynamic/ipo/'
AMR='https://snamr.shaanxi.gov.cn/sy/ztzl/cjscgpjz/jyzjz/ajgs/jyzjzjyajgs/'
FIN='https://www.xiancjf.com/'
XF='https://www.xfimc.com/news?menuId=505d16971dd84b2cb515519f51595514&tab=2'
RES='https://www.sxggzyjy.cn/'
NEWS={
 '陕煤集团':('陕西煤业化工集团有限责任公司','https://www.shccig.com/index/Lists/index.html?id=14'),
 '陕投集团':('陕西投资集团有限公司','https://www.sxigc.com/'),
 '陕财投':('陕西财金投资管理有限责任公司','https://www.sxcjtz.cn/'),
 '西安工投':('西安工业投资集团有限公司','https://xagytzjt.com/'),
 '西安财金':('西安财金投资管理有限公司',XF),
 '长安汇通':('长安汇通集团有限责任公司','https://www.ca-ht.com/lists/14'),
 '陕西水务':('陕西水务发展集团有限公司','https://www.sxswfzjt.com/news/6'),
 '陕旅集团':('陕西旅游集团有限公司','https://www.sxtourgroup.com/'),
 '陕西地矿':('陕西地矿集团有限公司','https://www.sndk.cn/'),
 '陕西国际经贸':('陕西国际经贸集团有限公司','https://www.siet.com.cn/'),
 '陕西有色':('陕西有色金属控股集团有限责任公司','https://www.yousergroup.com/'),
 '省国资委':('陕西省国资委','https://sxgz.shaanxi.gov.cn/sy/gzyw/'),
 '市国资委':('西安市国资委','https://gzw.xa.gov.cn/gzjg/gqxx/gqxx/1.html'),
}
FINKEY=re.compile('承销|发债|资产证券化|财务顾问|融资顾问|上市辅导|REITs|债券|债务融资工具|中期票据|证券服务',re.I)
LOCAL=re.compile('陕西|西安|咸阳|宝鸡|渭南|汉中|铜川|商洛|榆林|安康|杨凌|延安|西咸')
DATE=re.compile(r'20\d\d[-./年]\d{1,2}[-./月]\d{1,2}日?')

def eid(name):return 'o'+digest(name)
def parse_day(s):
    match=DATE.search(s or '')
    if not match:return ''
    bits=[int(v) for v in re.findall(r'\d+',match.group())]
    try:return datetime(*bits).date().isoformat()
    except ValueError:return ''

def release(org,date,title,kind,source,url,**extra):
    check(START<=date<=TODAY and title and url.startswith('https://'),'日期或来源待核')
    return dict(id='r'+digest(org,url,date),org=org,date=date,kind=kind,title=title,source=source,links=[[url,title]],**extra)

def ipo_new(exchange):
    rows=[]
    if exchange=='上交所':
        data=get_json('https://query.sse.com.cn/statusAction.do',params={'isPagination':'true','sqlId':'SH_XM_LB',
            'stockAuditNum':'','issuerName':'','province':'陕西','stockAuditStatus':'','stockType':'',
            'auditType':'','startDate':'','endDate':'','issueMarketType':'1,2','bizType':'1',
            'order':'updateDate|desc','pageHelp.pageSize':'100','pageHelp.pageNo':'1'})
        check(len(data['result'])==int(data['pageHelp']['total'])>0,'上交所分页不完整')
        for r in data['result']:
            name=re.split(r'首次公开发行',r['stockAuditName'])[0]
            date=datetime.strptime(r['updateDate'][:8],'%Y%m%d').date().isoformat()
            link=SSE
            info='审核项目更新'
            if date<START:continue
            check(r.get('uniformCode','').startswith('9161') or LOCAL.search(name),'上交所属地待确认')
            if r['stockAuditNum']=='2135' and date=='2026-12-02' and r.get('currStatus')==2:
                link='https://static.sse.com.cn/stock/disclosure/announcement/c/202612/002135_20261202_OQV1.pdf'
                info='科创板项目已问询，更新招股说明书'
            rows.append((name,date,link,info))
    else:
        data=get_json('https://www.szse.cn/api/ras/projectrends/query',params={'location':'陕西','bizType':'1',
                    'pageSize':100,'pageIndex':0,'orderBy':'updtdt|desc'})
        check(len(data['data'])==int(data['totalSize'])>0,'深交所分页不完整')
        for r in data['data']:
            check(r.get('regloc')=='陕西','注册地与查询不符')
            rows.append((r['cmpnm'],r['updtdt'][:10],SZSE+'detail/index.html?id='+str(r['prjid']),r['prjst']))
    events=[]
    others={}
    for name,date,link,stage in rows:
        if not START<=date<=TODAY:continue
        key=eid(name)
        others[key]=dict(name=name,kind='ipo',scope='交易所项目',src=link)
        events.append(release(key,date,exchange+' IPO · '+stage,'IPO进展',exchange,link,level='公示字段',dateType='更新日'))
    return events,others,f'按陕西注册地对照 {len(rows)} 个项目，仅收录 2026 年起的更新。每个项目取该次查询的最新状态。'

def cases():
    idx=soup(grab(AMR))
    matches=idx.select('li.list-item a[href]')
    check(matches,'经营者集中目录为空')
    result=[]
    for row in matches:
        t=row.select_one('.text')
        date=parse_day(row.get_text())
        if not (t and START<=date<=TODAY):continue
        title=clean(t.get_text())
        if not LOCAL.search(title):continue
        url=urljoin(AMR,row['href'])
        check(url.startswith(AMR),'公示链接不在原栏目')
        result.append(release('amr',date,title,'经营者集中','陕西省市场监管局',url,level='官方目录',
             body='进入经营者集中简易案件公示。公示本身不能证明交易已获批准或完成交割。'))
    return result,{},f'简易案件公示首屏 {len(matches)} 条，标题须含陕西地名。审批结果另查。'

def financing():
    j=get_json(FIN+'dev-api/api/exam/v1/homepageNews/list',params=dict(pageNum=1,pageSize=20,statu=1,newsType='1'))
    check(j['code']==200 and j['data']['list'],'西财金服目录异常')
    events=[]
    for r in j['data']['list']:
        if not r.get('publishDate'):continue
        d=datetime.fromisoformat(r['publishDate']).astimezone(CN).date().isoformat()
        t=clean(r['title'])
        if not (START<=d<=TODAY and re.search(r'完成.{0,24}融资|获投|完成.{0,12}转股',t)):continue
        raw=get_json(FIN+'dev-api/api/exam/v1/news/'+str(r['id']))['data']
        check(str(raw['id'])==str(r['id']) and clean(raw['title'])==t,'西财金服详情不一致')
        if not LOCAL.search(clean(raw['content'])):continue
        events.append(release('xfin',d,t,'股权融资','西财金服',FIN+'#/newsDetail?id='+str(r['id']),level='公开报道',dateType='发布日'))
    return events,{},'西安市科技金融公共服务平台最近 20 条，核对标题、详情 ID 和陕西地名。'

def state_rows(name,url,idx):
    if name=='西安财金':
        for tag in idx.select('#newbox1 [onclick]'):
            text=tag['onclick']
            if not text.startswith('details({'):continue
            r=json.loads(text[8:].rstrip(');'))
            yield r['title'],parse_day(r['happendTime']),urljoin(url,'/detail?'+urlencode({'postId':r['id'],'menuId':r['menuId']}))
        return
    if name=='陕煤集团':
        for tag in idx.select('.xinwen-list2 li a[href*="/Article/"]'):
            yield clean(tag.get_text()),parse_day(tag.parent.get_text()),urljoin(url,tag['href'])
        return
    for a in idx.select('a[href]'):
        href=urljoin(url,a['href'])
        if urlsplit(href).hostname!=urlsplit(url).hostname or not href.startswith('https://') or href.split('#')[0]==url:continue
        t=clean(a.get('title') or (a.select_one('h3,h2,h4') or a).get_text(' ',strip=True)).replace('\u200b','')
        t=DATE.sub('',t).strip(' |·-')
        if not 9<=len(t)<=104:continue
        date=parse_day(a.get_text())
        if not date:
            for p in [a.parent,a.find_parent('li'),a.parent.parent]:
                if not p:continue
                s=clean(p.get_text())
                if len(s)<330 and len(set(DATE.findall(s)))==1:
                    date=parse_day(s)
                    break
        if date:yield t,date,href

def state(name,url):
    index=soup(grab(url,tries=1,timeout=(6,12)))
    rows={u:(title,d) for title,d,u in state_rows(name,url,index) if d}
    check(rows,'未识别带日期和链接的栏目')
    items=[]
    for href,(title,d) in rows.items():
        if not START<=d<=TODAY:continue
        if re.search('获奖|榜单|荣获|入编|先进|获评|典型案例|培训|宣传|动员|聚焦|表彰|年鉴|学习|党课|讲座|调研|评审公示|招聘|警示|基金中心|纪律|成果展|解读',title):continue
        kind=next((t for t,p in [('资产交易','股权转让|收购|并购|重组|资产转让|资产盘活|破产重整'),('企业融资','增资|完成.{0,16}融资|转股|首发|上市|股权投资|发行.*债|发债|REITs|资产证券化|基金.{0,10}(设立|成立|签约|备案|落地|投资)'),
         ('合作签约','签署|签约|签订|达成战略合作|战略合作协议'),('项目进展','正式开工|正式投产|项目投运|中标.{0,20}项目')] if re.search(p,title,re.I)),None)
        if not kind:continue
        subject=NEWS[name][0]
        items.append(release(eid(subject),d,title,kind,name,href,level='官方目录',dateType='发布日'))
    return items,{},f'读取当期栏目 {len(rows)} 条可识别日期的链接，仅取资本运作、签约及重点项目标题。'

def tender():
    records={}
    for keyword in ('承销','融资顾问','资产证券化','上市辅导'):
        payload=dict(esdsid='1',token='',pn=0,rn=50,sdt='',edt='',wd=keyword,inc_wd='',exc_wd='',fields='title',
          cnum='001',sort='{"webdate":"0"}',ssort='title',cl=5000,cutIngore='title;linkurl',terminal='',
          condition=[],time=[],highlights='title',statistics=None,unionCondition=None,accuracy='',
          noParticiple='1',searchRange=[],isBusiness='1')
        j=get_json(RES+'inteligentsearch_new/rest/esinteligentsearch/getFullTextDataNew',json=payload,tries=1)
        hits=j['result']['records']
        check(isinstance(hits,list),'未返回采购结果')
        for x in hits:
            t=clean(x['title'])
            d=parse_day(x['webdate'])
            url=urljoin(RES,x['linkurl'])
            if not (START<=d<=TODAY and FINKEY.search(t) and url.startswith(RES)):continue
            records[url]=release('tender',d,t,'金融招采','陕西公共资源交易平台',url,level='官方目录')
    return list(records.values()),{},'按承销、融资顾问、资产证券化、上市辅导各取最新 50 条。'

def run():
    orgs={}
    for n,area,link in SEEDS['state']:
        orgs[eid(n)]=dict(name=n,kind='state',scope=area,asof='2026-07-28',src=link)
    for alias,(n,u) in NEWS.items():
        orgs.setdefault(eid(n),dict(name=n,kind='state' if '国资委' not in n else 'source',scope='公开平台',src=u))
        orgs[eid(n)]['alias']=alias
    for name in SEEDS['ipo']['names']:
        orgs[eid(name)]=dict(name=name,kind='ipo',scope='2026 年后备 A 档',asof=SEEDS['ipo']['date'],src=SEEDS['ipo']['url'])
    for k,n,u in [('amr','陕西省市场监管局',AMR),('xfin','西财金服',FIN),('tender','金融招采',RES)]:
        orgs[k]=dict(name=n,kind='source',src=u,scope='公开目录')
    tasks=[('上交所 · IPO',SSE,lambda:ipo_new('上交所')),('深交所 · IPO',SZSE,lambda:ipo_new('深交所')),
        ('陕西省市场监管局',AMR,cases),('西财金服',FIN,financing),('陕西公共资源交易平台',RES,tender)]
    for k,(name,u) in NEWS.items():
        tasks.append((k,u,lambda k=k,u=u:state(k,u)))
    reports=[]
    events=[]
    with ThreadPoolExecutor(5) as pool:
        jobs=[pool.submit(f) for k,u,f in tasks]
        for job,(k,u,fn) in zip(jobs,tasks):
            try:
                items,other,note=job.result()
                for x,m in other.items():orgs.setdefault(x,m)
                for e in items:
                    if e['org']=='amr':e['tags']=['deal']
                    if e['org']=='xfin' or e['kind']=='企业融资':e['tags']=['ipo']
                    if e['org']=='tender':e['tags']=['tender']
                    if e['kind']=='资产交易':e['tags']=['deal']
                    if k in NEWS:e.setdefault('tags',[]).append('state')
                events+=items
                reports.append(status(k,u,1,1,note,count=len(items)))
            except Exception as e:
                reports.append(status(k,u,0,1,'未取得有效结果，沿用已有记录。'+brief(e)))
            print(k,reports[-1]['done'],reports[-1].get('count'),reports[-1]['note'][:45],flush=True)
    write(WORK/'regional.json',dict(at=now(),orgs=orgs,events=events,reports=reports))

if __name__=='__main__':run()
