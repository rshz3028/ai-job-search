# Build a part-time CV variant with qualities/skills tailored to a job type.
# Usage: python tools/parttime_cv.py <Slug>:<kind>[:<custom headline>] ...  -> cv/<First_Last>_CV_<Slug>.pdf (name from user/profile.json)
#        python tools/parttime_cv.py --kinds                       # list the kinds in your variants file
#        python tools/parttime_cv.py --import-legacy <old parttime_cv.py>   # one-time: move pre-split variants into user/
#
# Everything about the person is data, not code: the variants file (user/parttime_cv.json, else the example in
# user.example/) holds each kind's headline, skills, qualities and profile text, the sentences that open the profile,
# which experience entries each layout moves around (matched by a word in the entry title), and the technical
# experience/projects used by technical kinds. The base CVs are cv/main_parttime_fr.json and cv/main_parttime_en.json
# (personal, gitignored).
#   French kinds: sidebar skills/qualities and the first experience entry's bullet order (order=[...]); kinds with
#     "food": true move fr_layout.food_entry in (at fr_layout.food_insert_at) and drop fr_layout.food_replaces.
#   English kinds ("lang": "en"): "hotel_order" uses hotel_layout (hospitality first, then other experience);
#     "projects" uses tech_experience + tech_projects (technical experience and projects first, other jobs after).
import ast,json,copy,sys,os,shutil
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,'tools'))
import paths  # noqa: E402

VARIANTS_FILE='parttime_cv.json'


def load_variants():
    return json.loads(paths.user_file(VARIANTS_FILE).read_text(encoding='utf-8'))


def _literal(node):
    """ast.literal_eval plus dict(key=value, ...) calls (the old variant table was written with them)."""
    if isinstance(node,ast.Call) and getattr(node.func,'id','')=='dict' and not node.args:
        return {k.arg:_literal(k.value) for k in node.keywords}
    if isinstance(node,ast.Dict):
        return {_literal(k):_literal(v) for k,v in zip(node.keys,node.values)}
    if isinstance(node,(ast.List,ast.Tuple)):
        return [_literal(e) for e in node.elts]
    return ast.literal_eval(node)


def import_legacy(src):
    """Read the variant tables of a pre-split parttime_cv.py (parsed, never executed) into user/parttime_cv.json."""
    with open(src,encoding='utf-8') as fh:
        tree=ast.parse(fh.read())
    found={}
    for node in tree.body:
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
            name=node.targets[0].id
            if name in ('V','INNSPARK','TECH_PROJECTS','EN_PROFILE_START'):
                try:
                    found[name]=_literal(node.value)
                except ValueError:
                    pass
    picks=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.FunctionDef) and node.name=='hotel_sections':
            for c in ast.walk(node):
                if isinstance(c,ast.Call) and getattr(c.func,'id','')=='pick' and c.args and isinstance(c.args[0],ast.Constant):
                    picks.append(c.args[0].value)
    if 'V' not in found:
        raise SystemExit(f'{src}: no V = {{...}} variant table found')
    out={'_about':f'Imported from {os.path.basename(src)} by --import-legacy. Check fr_profile_start, fr_language_line '
                  'and fr_layout against the old make() function: they were inline code and are not imported.',
         'fr_profile_start':'',
         'fr_language_line':'',
         'en_profile_start':found.get('EN_PROFILE_START',''),
         'fr_layout':{'food_entry':'','food_replaces':'','food_insert_at':2},
         'hotel_layout':{'hotel':picks[0] if picks else '','main':picks[1] if len(picks)>1 else '',
                         'other':picks[2:],'trim_first_bullet':picks[2:3]},
         'tech_experience':found.get('INNSPARK',{}),
         'tech_projects':found.get('TECH_PROJECTS',{}),
         'variants':found['V']}
    dst=paths.USER/VARIANTS_FILE
    if dst.exists():
        raise SystemExit(f'{dst} exists: move it away first')
    dst.parent.mkdir(parents=True,exist_ok=True)
    dst.write_text(json.dumps(out,ensure_ascii=False,indent=1),encoding='utf-8')
    print(f'wrote {dst}: {len(out["variants"])} kinds; now fill fr_profile_start, fr_language_line and fr_layout by hand')


def tech_sections(c,v,D):
    ents=c['sections'][1]['entries']
    pick=lambda key: copy.deepcopy(next(e for e in ents if key in e['title']))
    other=[pick(k) for k in v['other']]
    for e in other: e['bullets']=e['bullets'][:2]
    c['sidebar'][0]['heading']='Technical skills'
    exp=D.get('tech_experience') or {}
    c['sections'][1]={'heading':'Technical Experience','entries':[copy.deepcopy(exp)] if exp else []}
    c['sections'].insert(2,{'heading':'Projects','entries':[copy.deepcopy(D['tech_projects'][k]) for k in v['projects']]})
    c['sections'].insert(3,{'heading':'Other Experience','entries':other})


def hotel_sections(c,v,D):
    L=D['hotel_layout']
    ents=c['sections'][1]['entries']
    pick=lambda key: next(e for e in ents if key in e['title'])
    hotel,main=pick(L['hotel']),pick(L['main'])
    others=[pick(k) for k in L.get('other',[])]
    hotel['bullets']=[hotel['bullets'][i] for i in v['hotel_order']]
    main['bullets']=[main['bullets'][i] for i in v['g20_order' if 'g20_order' in v else 'main_order']]
    for e in others:
        if any(k in e['title'] for k in L.get('trim_first_bullet',[])):
            e['bullets']=e['bullets'][1:]
    c['sections'][1]={'heading':'Hospitality and Customer Service','entries':[hotel,main]}
    c['sections'].insert(2,{'heading':'Other Experience','entries':others})


def make(slug,kind,extra_head=None):
    import user_profile,docbuild  # the one profile every track reads
    D=load_variants()
    town=user_profile.contact('location').split(',')[0].strip()
    os.chdir(os.path.join(ROOT,'cv'))
    v=D['variants'][kind]; en=v.get('lang')=='en'
    c=copy.deepcopy(json.load(open('main_parttime_en.json' if en else 'main_parttime_fr.json',encoding='utf-8')))
    c['headline']=extra_head or v['head']
    c['sidebar'][0]['bullets']=v['skills']
    c['sidebar'][2]['bullets']=v['qual']
    if en:
        c['sections'][0]['text']=D.get('en_profile_start','')+v['prof']
        if 'hotel_order' in v: hotel_sections(c,v,D)
        if 'projects' in v: tech_sections(c,v,D)
    else:
        lang_line=D.get('fr_language_line','')
        c['sections'][0]['text']=(D.get('fr_profile_start','').format(town=town)+v['prof']
                                  +("" if not lang_line or "nglais" in v['prof'] else lang_line))
        ents=c['sections'][1]['entries']
        first=c['sections'][1]['entries'][0]['bullets']
        ents[0]['bullets']=[first[i] for i in v['order']]
        F=D.get('fr_layout') or {}
        food=next((e for e in ents if F.get('food_entry') and F['food_entry'] in e['title']),None)
        if food is not None:
            ents[:]=[e for e in ents if (e is not food)
                     and not (v.get('food') and F.get('food_replaces') and F['food_replaces'] in e['title'])]
            if v.get('food'): ents.insert(int(F.get('food_insert_at',2)),food)
    f=f'pt_{slug}'
    user_profile.hydrate_cv(c)  # name, contact, languages, education/experience titles and dates from the profile
    json.dump(c,open(f+'.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
    pdf=docbuild.build_one('cv',f,docbuild.template('cv'))
    out=f'{docbuild.file_stem()}_CV_{slug}.pdf'
    shutil.copy(pdf,out)
    print(slug,f'Pages: {docbuild.pages(pdf)}',out)


if __name__=='__main__':
    args=sys.argv[1:]
    if args[:1]==['--import-legacy']:
        import_legacy(args[1]); sys.exit(0)
    if args[:1]==['--kinds'] or not args:
        D=load_variants()
        for k,v in D['variants'].items():
            print(f"{k:<14} {v.get('lang','fr')} | {v['head']}")
        sys.exit(0)
    for a in args:
        parts=a.split(':',2); make(parts[0],parts[1],parts[2] if len(parts)>2 else None)
