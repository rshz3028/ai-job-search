# Build a part-time CV variant with qualities/skills tailored to a job type.
# Usage: python tools/parttime_cv.py <Slug>:<kind>[:<custom headline>] ...  -> cv/<First_Last>_CV_<Slug>.pdf (name from user/profile.json)
#   French kinds (cv/main_parttime_fr.json): caisse | stock | proprete (cleaning) | resto | vente | service | cuisine (commis, plonge, aide cuisine)
#   The ashram kitchen volunteering (2022) shows only on food kinds (resto, cuisine, service), where it replaces the tutoring entry.
#   English hotel kinds (cv/main_parttime_en.json, for English-speaking hotels in Paris):
#     hotel (day/weekend reception) | hotel_night (night receptionist) | hotel_service (room service, guest services)
#   Hotel kinds put the hotel job first under "Hospitality and Customer Service", then "Other Experience".
#   English technical kinds (candidate 2026-11-23, part-time jobs that use the engineering skills):
#     tech_it (IT support / helpdesk) | tech_elec (electronics, lab or repair technician) | tech_dev (student developer, Python, data)
#   Technical kinds put the Innspark internship and 2-3 projects first, then the student jobs under "Other Experience".
import json,copy,subprocess,sys,os,shutil
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,'tools'))
import user_profile,docbuild  # the one profile every track reads
TOWN=user_profile.contact('location').split(',')[0].strip()
os.chdir(os.path.join(ROOT,'cv'))
base=json.load(open('main_parttime_fr.json',encoding='utf-8'))
base_en=json.load(open('main_parttime_en.json',encoding='utf-8'))
G=base['sections'][1]['entries'][0]['bullets']  # caisse, accueil, réception, propreté
V={
 'caisse':dict(head="Étudiant international — hôte de caisse, temps partiel",
   skills=["Tenue de caisse (espèces, carte)","Accueil et conseil client","Encaissement et rendu de monnaie","Mise en rayon et rangement","Outils informatiques (Excel, Word)"],
   qual=["Souriant et à l'écoute des clients","Rigoureux et honnête avec l'argent","Rapide et précis aux heures de pointe","Fiable et ponctuel"],
   prof="Expérience en supermarché à la caisse : encaissement en espèces et par carte, accueil des clients et aide pour trouver les produits.", order=[0,1,2,3]),
 'stock':dict(head="Étudiant international — préparation de commandes, stock et mise en rayon",
   skills=["Préparation et contrôle des commandes","Réception, stock, mise en rayon","Déchargement des livraisons","Propreté, hygiène et sécurité","Tenue de caisse, accueil client"],
   qual=["Organisé et méthodique","Précis, attentif aux détails","Résistant au travail physique","Fiable et ponctuel"],
   prof="Expérience en supermarché : réception des livraisons, gestion du stock, mise en rayon quotidienne, mais aussi caisse et aide aux clients.", order=[2,3,0,1]),
 'proprete':dict(head="Étudiant international — agent de propreté, temps partiel",
   skills=["Nettoyage et entretien des locaux","Propreté, hygiène et sécurité","Contrôle des chambres (hôtel)","Rangement et gestion du stock","Respect des protocoles"],
   qual=["Soigneux et minutieux","Matinal et ponctuel","Autonome et fiable","Résistant au travail physique"],
   prof="Expérience en supermarché (propreté et rangement des allées et du magasin, réception des livraisons) et en hôtel (contrôle des chambres).", order=[3,2,0,1]),
 'resto':dict(food=True,head="Étudiant international — équipier polyvalent restauration",
   skills=["Accueil et service client","Tenue de caisse (espèces, carte)","Propreté et règles d'hygiène","Réception et mise en place des produits","Travail en équipe"],
   qual=["Dynamique et souriant","Efficace pendant le rush","Rigoureux sur l'hygiène","Fiable et ponctuel"],
   prof="Expérience en supermarché : caisse, accueil des clients, réception et mise en rayon, propreté du magasin. Habitué aux journées rythmées (atelier deux-roues de 9 h à 22 h).", order=[0,1,3,2]),
 'cuisine':dict(food=True,head="Étudiant international — commis de cuisine / aide cuisine, temps partiel",
   skills=["Préparation des ingrédients","Travail en équipe en cuisine","Propreté et règles d'hygiène","Réception et rangement des produits","Rythme soutenu, horaires du soir"],
   qual=["Motivé et rapide à apprendre","Rigoureux sur l'hygiène","Résistant au travail physique","Fiable et ponctuel"],
   prof="Bénévole chaque soir au service traiteur de l'ashram Mata Amritanandamayi (Inde) pendant mes études : préparation des ingrédients, transport et service des repas. Expérience en supermarché : réception des livraisons, mise en rayon, propreté du magasin. Habitué aux journées rythmées (atelier deux-roues de 9 h à 22 h).", order=[2,3,0,1]),
 'vente':dict(head="Étudiant international — vente et conseil client, temps partiel",
   skills=["Accueil et conseil client","Tenue de caisse (espèces, carte)","Réassort et mise en rayon","Clientèle internationale (anglais courant)","Outils informatiques (Excel, Word)"],
   qual=["Souriant et à l'écoute","Bon communicant, explique clairement","Organisé, sens du rangement","Fiable et ponctuel"],
   prof="Expérience en supermarché : accueil des clients, aide pour trouver les produits, caisse, réassort. Anglais courant (français niveau A2), à l'aise avec une clientèle internationale.", order=[1,0,2,3]),
 'service':dict(food=True,head="Étudiant international — service en salle, temps partiel",
   skills=["Accueil et service client","Mise en place et débarrassage","Propreté et règles d'hygiène","Tenue de caisse","Travail en équipe"],
   qual=["Patient et bienveillant","À l'écoute, bon relationnel","Soigné et organisé","Fiable et ponctuel"],
   prof="Expérience au contact des clients en supermarché (accueil, conseil, caisse) et deux ans de cours particuliers qui m'ont appris la patience et l'écoute.", order=[1,0,3,2]),
 # English hotel variants. hotel_order indexes the hotel bullets (0 check-in/out, 1 calls/emails, 2 room inspections, 3 room service);
 # g20_order indexes the English G20 bullets (0 till, 1 greeting/helping, 2 deliveries/stock, 3 cleaning).
 'hotel':dict(lang='en',head="International student — part-time hotel receptionist (English-speaking)",
   skills=["Guest check-in and check-out","Reservations by phone and email","Room inspections and room service","Cash and card payments","Computer tools (Excel, Word, email)"],
   qual=["Friendly and welcoming","Calm and patient with guests","Works well under pressure","Reliable and punctual"],
   prof="Hotel front-desk experience in India: checking guests in and out, logging stays in the hotel system, handling reservation calls and guest emails, inspecting rooms and delivering room service. Customer service and cash and card payments at a Paris-area supermarket. Fluent in English (French at A2 level) and at ease with international guests. Reliable, punctual and quick to learn.",
   hotel_order=[0,1,2,3], g20_order=[1,0,3]),
 'hotel_night':dict(lang='en',head="International student — part-time night receptionist (English-speaking)",
   skills=["Guest check-in and check-out","Reservations by phone and email","Logging stays in the hotel system","Cash and card payments","Computer tools (Excel, Word, email)"],
   qual=["Comfortable on night shifts","Calm and patient with guests","Reliable and punctual","Friendly and welcoming"],
   prof="Hotel front-desk experience in India: checking guests in and out, logging each stay in the hotel system, answering reservation calls and guest emails, and inspecting rooms before arrivals. Customer service and cash and card payments at a Paris-area supermarket. Fluent in English (French at A2 level), at ease with international guests, and calm and dependable on night shifts.",
   hotel_order=[0,1,2,3], g20_order=[1,0,3]),
 'hotel_service':dict(lang='en',head="International student — part-time hotel guest services and room service (English-speaking)",
   skills=["Room service for guests","Room inspections before check-in","Guest check-in and check-out","Keeping spaces clean and tidy","Cash and card payments"],
   qual=["Friendly and welcoming","Attentive to detail and cleanliness","Comfortable with physical work","Reliable and punctual"],
   prof="Hotel experience in India: room service, room inspections after check-out and before check-in, guest check-in and check-out, and reservation calls. Customer service, cleaning and restocking at a Paris-area supermarket. Fluent in English (French at A2 level) and at ease with international guests. Reliable, punctual and quick to learn.",
   hotel_order=[3,2,0,1], g20_order=[1,3,0]),
 # English technical variants. projects = keys of TECH_PROJECTS, in order; other = other jobs kept, in order.
 'tech_it':dict(lang='en',head="International engineering student — part-time IT support (English-speaking)",
   skills=["Linux (Arch, embedded Linux), terminal","Python, C and C++","Hardware troubleshooting and repair","Git, Docker, SQL/MySQL","Microsoft Office (Word, Excel)"],
   qual=["Patient, explains things clearly","Methodical troubleshooter","Calm with users under pressure","Reliable and punctual"],
   prof="Engineering student in embedded systems with hands-on troubleshooting: debugged circuits and communication links during an embedded internship, installed and runs Arch Linux, and repaired electronics throughout college. Two years of tutoring in programming and electronics, so used to explaining technical problems simply. Customer service experience in a Paris-area supermarket. Fluent in English (French at A2 level), at ease with international users.",
   projects=['ros2','imu'], other=['G20','Tutor']),
 'tech_elec':dict(lang='en',head="International engineering student — part-time electronics and lab technician",
   skills=["Soldering and electronics repair","Oscilloscope and multimeter","PCB prototyping (KiCad)","Arduino, STM32, ESP32","CAN, UART, SPI, I²C"],
   qual=["Careful and precise","Methodical troubleshooter","Follows safety rules","Reliable and punctual"],
   prof="Engineering student in embedded systems with bench experience: built and debugged an OBD-II reader prototype with an oscilloscope and multimeter during an embedded internship, designed a solar charger PCB in KiCad, and repaired electronics throughout college. Used to fast-paced hands-on work (supermarket, motorbike workshop). Fluent in English (French A2).",
   projects=['solar','imu'], other=['G20','Motorolf']),
 'tech_dev':dict(lang='en',head="International engineering student — part-time student developer (Python, C/C++)",
   skills=["Python, C and C++","Linux, Git, Docker","SQL/MySQL, pandas, scikit-learn","OpenCV, ROS2","Claude Code (agentic coding)"],
   qual=["Quick learner","Methodical and precise","Works well in a team","Reliable and punctual"],
   prof="Engineering student in embedded systems who writes Python, C and C++: embedded C firmware during an internship, a C++ sensor-fusion application graded 20/20, and ROS2 robotics in Python. Builds automation pipelines with Claude Code. Two years of tutoring in programming. Fluent in English (French at A2 level), at ease in international teams.",
   projects=['imu','ros2','agentic'], other=['G20','Tutor']),
}
INNSPARK={'title':'Embedded Systems Intern – Innspark','dates':'Aug - Nov 2024','sub':'India – 4 months',
 'bullets':['Built an OBD-II reader prototype: circuit design, prototyping and embedded C firmware.',
            'Implemented CAN bus communication and OBD-II requests; debugged with an oscilloscope and multimeter.']}
TECH_PROJECTS={
 'imu':{'title':'Dual-IMU Orientation Estimation (R&D project, 20/20, ranked 1st of 11)','dates':'2026','sub':'ESIGELEC',
   'bullets':['C++ application reading two IMUs over serial, with Kalman filters, real-time 3D display and logging.']},
 'ros2':{'title':'Autonomous Navigation – ROS2 Mobile Robot','dates':'2026','sub':'ESIGELEC',
   'bullets':['ROS2 navigation in Python and C++; obstacle detection with OpenCV and YOLOv8; Docker, Gazebo.']},
 'solar':{'title':'24 V Solar MPPT Charger (BTech final-year project)','dates':'2025','sub':'Amrita Vishwa Vidyapeetham',
   'bullets':['Power stage on a prototype board then a custom KiCad PCB; bench-tested tracking, efficiency and protections.']},
 'agentic':{'title':'Automation Pipelines built with Claude Code','dates':'2026','sub':'Personal projects',
   'bullets':['Python pipelines with the Claude API, SQLite and Pytest; Chrome automation and PDF builds.']},
}
def tech_sections(c,v):
    ents=c['sections'][1]['entries']
    pick=lambda key: copy.deepcopy(next(e for e in ents if key in e['title']))
    other=[pick(k) for k in v['other']]
    for e in other: e['bullets']=e['bullets'][:2]
    c['sidebar'][0]['heading']='Technical skills'
    c['sections'][1]={'heading':'Technical Experience','entries':[copy.deepcopy(INNSPARK)]}
    c['sections'].insert(2,{'heading':'Projects','entries':[copy.deepcopy(TECH_PROJECTS[k]) for k in v['projects']]})
    c['sections'].insert(3,{'heading':'Other Experience','entries':other})
EN_PROFILE_START="International Master's student in Paris (ESIGELEC), available immediately for a part-time job, including evenings, nights and weekends. "
def hotel_sections(c,v):
    ents=c['sections'][1]['entries']
    pick=lambda key: next(e for e in ents if key in e['title'])
    hotel,g20,moto,tutor=pick('Hotel'),pick('G20'),pick('Motorolf'),pick('Tutor')
    hotel['bullets']=[hotel['bullets'][i] for i in v['hotel_order']]
    g20['bullets']=[g20['bullets'][i] for i in v['g20_order']]
    moto['bullets']=moto['bullets'][1:]  # keep pace + safety, drop the mechanical detail
    c['sections'][1]={'heading':'Hospitality and Customer Service','entries':[hotel,g20]}
    c['sections'].insert(2,{'heading':'Other Experience','entries':[moto,tutor]})
def make(slug,kind,extra_head=None):
    v=V[kind]; en=v.get('lang')=='en'; c=copy.deepcopy(base_en if en else base)
    c['headline']=extra_head or v['head']
    c['sidebar'][0]['bullets']=v['skills']
    c['sidebar'][2]['bullets']=v['qual']
    if en:
        c['sections'][0]['text']=EN_PROFILE_START+v['prof']
        if 'hotel_order' in v: hotel_sections(c,v)
        if 'projects' in v: tech_sections(c,v)
    else:
        c['sections'][0]['text']=("Étudiant international en Master à l'ESIGELEC, installé à "+TOWN+", disponible immédiatement pour un emploi à temps partiel, y compris le soir et le week-end. "+v['prof']+("" if "nglais" in v['prof'] else " Anglais courant ; français en cours d'apprentissage (niveau A2)."))
        ents=c['sections'][1]['entries']; ents[0]['bullets']=[G[i] for i in v['order']]
        ash=next(e for e in ents if 'ashram' in e['title'])
        ents[:]=[e for e in ents if (e is not ash) and not (v.get('food') and 'Professeur' in e['title'])]
        if v.get('food'): ents.insert(2,ash)  # date order: G20 2026, Motorolf 2025, ashram 2022, hotel 2021
    f=f'pt_{slug}'
    user_profile.hydrate_cv(c)  # name, contact, languages, education/experience titles and dates from the profile
    json.dump(c,open(f+'.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
    pdf=docbuild.build_one('cv',f,docbuild.template('cv'))
    out=f'{docbuild.file_stem()}_CV_{slug}.pdf'
    shutil.copy(pdf,out)
    print(slug,f'Pages: {docbuild.pages(pdf)}',out)
for a in sys.argv[1:]:
    parts=a.split(':',2); make(parts[0],parts[1],parts[2] if len(parts)>2 else None)
