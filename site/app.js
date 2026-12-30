const $=i=>document.getElementById(i),N=n=>Math.round(n).toLocaleString('en-US'),pa=D.cost.states.Pennsylvania;
const near=(n,s)=>N(Math.round(n/s)*s),usd=(n,s)=>'$'+near(n,s);
const lim=(a,b,n)=>Math.ceil(+(1.85*(a+b*(n-1))).toFixed(6)),OLD=n=>lim(15650,5500,n),NEW=n=>lim(15960,5680,n);
const S=(p,t,a,x)=>{const e=document.createElementNS('http://www.w3.org/2000/svg',t);for(const k in a)e.setAttribute(k,a[k]);if(x!=null)e.textContent=x;p.append(e);return e};
const tip=(e,h)=>{e.addEventListener('pointermove',v=>{const t=$('tip');t.textContent=h;t.style.opacity=1;t.style.left=Math.min(v.clientX+14,innerWidth-250)+'px';t.style.top=v.clientY+16+'px'});e.addEventListener('pointerleave',()=>$('tip').style.opacity=0)};
const INK='#111114',BLUE='#1638e6',GRAY='#9a9aa1',LINE='#c9c9ce';

if($('rows')){for(let n=1;n<=8;n++){const r=$('rows').insertRow();r.id='r'+n;r.innerHTML=`<td>${n}</td><td class="old">$${N(OLD(n))}</td><td class="new">$${N(NEW(n))}</td>`;$('size').add(new Option(n,n))}
function show(reset){const n=+$('size').value,i=$('inc');if(reset){i.min=Math.round(OLD(n)*.9/100)*100;i.max=Math.round(NEW(n)*1.07/100)*100;i.value=Math.round((OLD(n)+NEW(n))/200)*100}
 const v=+i.value;$('pay').textContent='$'+N(v);[[OLD(n),'a1'],[NEW(n),'a2']].forEach(([l,id])=>{const ok=v<=l;$(id).textContent=ok?'Within the limit':'Earns too much';$(id).className=ok?'yes':''});
 for(let k=1;k<=8;k++)$('r'+k).className=k==n?'on':''}
$('size').value=4;$('size').onchange=()=>show(true);$('inc').oninput=()=>show(false);show(true)}

const sm=pa.smooth,put=p=>pa.scenarios.find(s=>s.put_off==p).middle;
const fill=(i,v)=>{if($(i))$(i).textContent=v};
fill('gapText',`The estimate is ${near(sm.estimate,100)}, and survey error puts it between ${near(sm.estimate-1.96*sm.se,100)} and ${near(sm.estimate+1.96*sm.se,100)}.`);
fill('gapMax',usd(put(1),10000));
fill('gapTen',usd(put(.1),1000));
fill('neLow',near(pa.not_enrolled.children.low,1000));
fill('neHigh',near(pa.not_enrolled.children.high,1000));
fill('cost','$'+pa.monthly_cost.toFixed(2));
fill('lnk',N(D.links.links_checked));
fill('brk',Math.round(100*D.links.share)+'%');
fill('recN',D.cost.reconcile.before);

if($('curve')){const s=$('curve'),c=D.curve.filter(p=>p[0]>=.1),m=Math.max(...c.map(p=>p[1])),X=v=>20+v/4*600,Y=v=>280-v/m*230;
 const path=p=>p.map((q,i)=>(i?'L':'M')+X(q[0]).toFixed(1)+' '+Y(q[1]).toFixed(1)).join('');
 S(s,'path',{d:path(c)+`L${X(4)} 280L${X(c[0][0])} 280Z`,fill:'#dfe3ea'});
 const at=v=>{const t=(v-c[0][0])/.025,i=Math.min(Math.floor(t+1e-9),c.length-2),f=t-i;return c[i][1]*(1-f)+c[i+1][1]*f};
 const b=S(s,'path',{d:`M${X(sm.cut)} 280L${X(sm.cut)} ${Y(at(sm.cut))}L${X(1)} ${Y(at(1))}L${X(1)} 280Z`,fill:BLUE});
 S(s,'path',{d:path(c),fill:'none',stroke:INK,'stroke-width':2});S(s,'line',{x1:20,x2:620,y1:280,y2:280,stroke:INK});
 [[0,'$0'],[1,'WIC limit'],[2,'2 times'],[3,'3 times'],[4,'4 times']].forEach(([v,t])=>S(s,'text',{x:X(v),y:302,class:'s','text-anchor':v==0?'start':v==4?'end':'middle'},t));
 S(s,'line',{x1:X(1)-2,y1:Y(at(1))-4,x2:X(1)-2,y2:26,stroke:BLUE});S(s,'text',{x:X(1)-10,y:26,class:'b','text-anchor':'end',style:'fill:'+BLUE},'About 1,800 children');}

if($('squares')){const s=$('squares'),big=pa.not_enrolled.children.middle,L=380,l=L*Math.sqrt(sm.estimate/big);
 S(s,'rect',{x:0,y:10,width:L,height:L,fill:'#dfe3ea'});S(s,'rect',{x:L+36,y:10+L-l,width:l,height:l,fill:BLUE});
 S(s,'text',{x:20,y:52,class:'b',style:'font-size:30px'},'177,000');S(s,'text',{x:20,y:78},'eligible children not enrolled');
 S(s,'text',{x:L+36+l+14,y:L-22,class:'b',style:'font-size:22px'},'1,800');S(s,'text',{x:L+36+l+14,y:L-2},'affected by');S(s,'text',{x:L+36+l+14,y:L+17},'the old table')}

if($('file')){const s=$('file'),f=D.file.pa,k=600/f.missing;[['Census survey',f.at_least,BLUE],['If the survey mistook CHIP for Medicaid',f.worst_case,INK],['Medicaid enrollment records',f.official_at_least,INK]].forEach(([n,v,c],i)=>{const y=24+i*92;
 S(s,'text',{x:0,y:y-6},n);S(s,'rect',{x:0,y,width:600,height:40,fill:'#dfe3ea'});S(s,'rect',{x:0,y,width:v*k,height:40,fill:c});S(s,'text',{x:12,y:y+27,class:'b',style:'fill:#fff;font-size:19px'},'At least '+near(v,1000))});
 S(s,'line',{x1:600,x2:600,y1:18,y2:262,stroke:INK});S(s,'text',{x:600,y:284,class:'b','text-anchor':'end'},near(f.missing,1000)+' eligible, not in WIC')}

if($('pilots')){const s=$('pilots'),X=v=>150+v*3700;[0,.05,.1].forEach(v=>{S(s,'line',{x1:X(v),x2:X(v),y1:34,y2:250,stroke:v?LINE:INK});S(s,'text',{x:X(v),y:274,class:'s','text-anchor':'middle'},v*100+'%')});
 S(s,'circle',{cx:156,cy:10,r:7,fill:BLUE});S(s,'text',{x:170,y:15},'Got texts');S(s,'circle',{cx:276,cy:10,r:6,fill:'#fff',stroke:INK,'stroke-width':2.5});S(s,'text',{x:290,y:15},'No texts');
 Object.entries(D.file.pilots).forEach(([n,[a,b]],i)=>{const y=62+i*52;S(s,'text',{x:0,y:y+5},n);S(s,'line',{x1:X(a),x2:X(b),y1:y,y2:y,stroke:GRAY,'stroke-width':3});S(s,'circle',{cx:X(b),cy:y,r:7,fill:'#fff',stroke:INK,'stroke-width':2.5});S(s,'circle',{cx:X(a),cy:y,r:8,fill:BLUE});
  const d=(a-b)*100;S(s,'text',{x:X(Math.max(a,b))+18,y:y+5,class:'b'},(d>0?'+':'\u2212')+Math.abs(d).toFixed(1)+(i?'':' points'));const h=S(s,'rect',{x:150,y:y-22,width:470,height:44,fill:'transparent'});tip(h,`${n}: ${(a*100).toFixed(1)}% enrolled with texts, ${(b*100).toFixed(1)}% without`)})}

if($('tR')){window.need=(b,d)=>{const n=b+d;return Math.ceil((1.959963985+.841621234)**2*(b*(1-b)+n*(1-n))/d**2)};
 const go=()=>{const d=+$('tR').value,n=need(D.file.trial.base,d/100);$('tLift').textContent=d.toFixed(1)+(d==1?' point':' points');$('tN').textContent=N(n);
  $('tNote').textContent=`From 7% enrolling to ${(7+d).toFixed(1)}%. If the new message wins by that much, use it for everyone.`};$('tR').oninput=go;go()}

if($('ages')){const s=$('ages'),X=i=>70+i*112,Y=v=>300-v*2.95;[0,25,50,75].forEach(v=>{S(s,'line',{x1:40,x2:530,y1:Y(v),y2:Y(v),stroke:v?LINE:INK});S(s,'text',{x:32,y:Y(v)+5,class:'s','text-anchor':'end'},v+(v==75?'%':''))});
 ['Under 1','1','2','3','4'].forEach((t,i)=>S(s,'text',{x:X(i),y:325,class:'s','text-anchor':'middle'},t));S(s,'text',{x:X(2),y:350,class:'s','text-anchor':'middle'},"Child's age");
 [[2,GRAY,'United States'],[1,BLUE,'Pennsylvania']].forEach(([k,c,name])=>{S(s,'path',{d:D.cover.map((r,i)=>(i?'L':'M')+X(i)+' '+Y(r[k])).join(''),fill:'none',stroke:c,'stroke-width':k==1?4:2.5});
  D.cover.forEach((r,i)=>{S(s,'circle',{cx:X(i),cy:Y(r[k]),r:k==1?6:4.5,fill:c,stroke:'#fff','stroke-width':2});const h=S(s,'circle',{cx:X(i),cy:Y(r[k]),r:18,fill:'transparent'});tip(h,`${name}, ${i?'age '+i:'under 1'}: ${r[k]}%`);
   if(i==0||i==4)S(s,'text',{x:X(i),y:Y(r[k])+(k==1?27:-14),class:'b','text-anchor':'middle'},Math.floor(r[k]+.5)+'%')});
  const e=D.cover[4][k];S(s,'text',{x:X(4)+20,y:Y(e)+5,class:k==1?'b':''},name)})}

if($('map')){const at={AK:[0,0],ME:[0,10],VT:[1,9],NH:[1,10],WA:[2,0],ID:[2,1],MT:[2,2],ND:[2,3],MN:[2,4],IL:[2,5],WI:[2,6],MI:[2,7],NY:[2,8],RI:[2,9],MA:[2,10],OR:[3,0],NV:[3,1],WY:[3,2],SD:[3,3],IA:[3,4],IN:[3,5],OH:[3,6],PA:[3,7],NJ:[3,8],CT:[3,9],CA:[4,0],UT:[4,1],CO:[4,2],NE:[4,3],MO:[4,4],KY:[4,5],WV:[4,6],VA:[4,7],MD:[4,8],DE:[4,9],AZ:[5,1],NM:[5,2],KS:[5,3],AR:[5,4],TN:[5,5],NC:[5,6],SC:[5,7],DC:[5,8],OK:[6,3],LA:[6,4],MS:[6,5],AL:[6,6],GA:[6,7],HI:[7,0],TX:[7,3],FL:[7,8]};
 for(const k in at){const e=document.createElement('span'),r=D.states[k];e.textContent=k;e.style.gridRow=at[k][0]+1;e.style.gridColumn=at[k][1]+1;if(r=='out of date')e.className='old';else if(r!='current')e.className='no';tip(e,k+': '+(r=='current'?"this year's limits":r=='out of date'?"last year's limits":"couldn't be read"));$('map').append(e)}}

if($('okla')){const s=$('okla'),o=D.oklahoma,k=600/o.yearly,a=o.monthly*k;S(s,'text',{x:0,y:16},'Monthly file');S(s,'rect',{x:0,y:26,width:a,height:38,fill:'#dfe3ea'});S(s,'rect',{x:a+2,y:26,width:600-a-2,height:38,fill:BLUE});
 S(s,'text',{x:12,y:51,class:'b'},N(o.monthly)+' state program');S(s,'text',{x:a+14,y:51,class:'b',style:'fill:#fff'},N(o.yearly-o.monthly)+' tribal');
 S(s,'text',{x:0,y:108},'Yearly file');S(s,'rect',{x:0,y:118,width:600,height:38,fill:INK});S(s,'text',{x:12,y:143,class:'b',style:'fill:#fff'},N(o.yearly))}

if($('flip')){const s=$('flip'),e=D.cost.county_effect,X=v=>470+v*52,row=(y,t,v,lo,hi,c)=>{S(s,'text',{x:0,y:y-16},t);if(lo!=null)S(s,'line',{x1:X(lo),x2:X(hi),y1:y,y2:y,stroke:c,'stroke-width':3});S(s,'circle',{cx:X(v),cy:y,r:7,fill:c});S(s,'text',{x:X(lo!=null?hi:v)+14,y:y+5,class:'b'},(v>0?'+':'−')+Math.abs(v).toFixed(1)+'%')};
 S(s,'line',{x1:X(0),x2:X(0),y1:14,y2:160,stroke:INK});S(s,'text',{x:X(0),y:180,class:'s','text-anchor':'middle'},'No change');
 row(52,'Counties compared directly',e.without_controls*100,null,null,GRAY);row(124,'Same county over time',e.effect*100,e.low*100,e.high*100,BLUE)}


if($('rank')){const s=$('rank'),d=[...D.national].sort((a,b)=>a.rate-b.rate),X=i=>52+i*20.6,Y=v=>350-(v-.3)*560;
 [.4,.6,.8].forEach(v=>{S(s,'line',{x1:40,x2:1092,y1:Y(v),y2:Y(v),stroke:LINE});S(s,'text',{x:32,y:Y(v)+5,class:'s','text-anchor':'end'},v*100+'%')});
 d.forEach((r,i)=>{const p=r.state=='PA',c=p?BLUE:GRAY,lo=r.rate-1.96*r.rate_se,hi=r.rate+1.96*r.rate_se;S(s,'line',{x1:X(i),x2:X(i),y1:Y(lo),y2:Y(hi),stroke:c,'stroke-width':p?3:1.5});S(s,'circle',{cx:X(i),cy:Y(r.rate),r:p?7:4.5,fill:p?BLUE:INK});
  S(s,'text',{x:X(i),y:376,class:p?'b':'s','text-anchor':'middle',style:'font-size:11.5px'+(p?';fill:'+BLUE:'')},r.state);const h=S(s,'rect',{x:X(i)-10,y:20,width:20,height:365,fill:'transparent'});tip(h,`${r.name}: ${(r.rate*100).toFixed(0)}% enrolled (${(lo*100).toFixed(0)} to ${(hi*100).toFixed(0)}%). About ${near(r.missing,1000)} eligible children are not.`)});
 S(s,'text',{x:X(3),y:Y(.62),class:'b',style:'fill:'+BLUE},'Pennsylvania, 44%');S(s,'line',{x1:X(3),x2:X(3),y1:Y(.61),y2:Y(.49),stroke:BLUE})}
if($('agree')){const s=$('agree'),X=v=>60+(v-.35)*1150,Y=v=>370-(v-.35)*740;S(s,'line',{x1:X(.35),y1:Y(.35),x2:X(.8),y2:Y(.8),stroke:LINE,'stroke-width':2});
 [.4,.5,.6,.7,.8].forEach(v=>{S(s,'text',{x:X(v),y:394,class:'s','text-anchor':'middle'},v*100+'%');S(s,'text',{x:48,y:Y(v)+5,class:'s','text-anchor':'end'},v*100+'%')});
 S(s,'text',{x:X(.8),y:414,class:'s','text-anchor':'end'},'USDA, 2023');S(s,'text',{x:0,y:16,class:'s'},'This study, 2026');
 D.national.forEach(r=>{const p=r.state=='PA',c=S(s,'circle',{cx:X(r.usda_rate),cy:Y(r.rate),r:p?8:5.5,fill:p?BLUE:INK,stroke:'#fff','stroke-width':1.5});tip(c,`${r.name}: ${(r.rate*100).toFixed(0)}% here, ${(r.usda_rate*100).toFixed(0)}% from USDA`);
  if(['PA','VT','CA','DE','GA'].includes(r.state))S(s,'text',{x:X(r.usda_rate)+(p||r.state=='CA'?0:12),y:Y(r.rate)+(p?30:r.state=='CA'?-14:5),class:p?'b':'s','text-anchor':p||r.state=='CA'?'middle':'start'},r.name)})}


if($('pa')){const s=$('pa'),C=D.county,P={};s.setAttribute('viewBox',`0 0 962 ${D.shapes.height+2}`);
 const pct=v=>Math.round(v*100),info=c=>{Object.values(P).forEach(p=>p.classList.remove('sel'));P[c.fips].classList.add('sel');$('cinfo').textContent=c.eligible<300?`${c.county} County: too few young children for a reliable estimate.`:`${c.county} County: about ${near(c.eligible,100)} children qualify and ${near(c.enrolled,10)} are enrolled, or ${pct(c.rate)}% (${pct(c.rate_low)} to ${Math.min(100,pct(c.rate_high))}%).`};
 C.forEach(c=>{const p=P[c.fips]=S(s,'path',{d:D.shapes.paths[c.fips],tabindex:0,role:'button','aria-label':c.county+' County'});p.onclick=()=>info(c);p.onkeydown=e=>{if(e.key=='Enter'||e.key==' '){e.preventDefault();info(c)}};tip(p,`${c.county}: about ${near(c.not_enrolled,c.not_enrolled<1000?10:100)} not enrolled`)});
 const all=C.reduce((a,c)=>a+c.not_enrolled,0),byNeed=[...C].sort((a,b)=>b.not_enrolled-a.not_enrolled);
 window.plan=(n,r)=>{const a=byNeed.filter(c=>c.rural).slice(0,r);return [...a,...byNeed.filter(c=>!a.includes(c)).slice(0,n-a.length)].sort((x,y)=>y.not_enrolled-x.not_enrolled)};
 const draw=()=>{const n=+$('nC').value;$('nR').max=Math.min(12,n);const r=Math.min(+$('nR').value,n),k=plan(n,r),t=k.reduce((a,c)=>a+c.not_enrolled,0);$('nOut').textContent=n;$('rOut').textContent=r;
  C.forEach(c=>{const p=P[c.fips],sel=p.classList.contains('sel');p.setAttribute('class',(k.includes(c)?'on'+(c.rural?' r':''):'')+(sel?' sel':''))});
  $('reach').textContent=near(t,100);$('reach2').textContent=`children, ${pct(t/all)}% of those in the state who qualify but aren't enrolled`;$('picks').innerHTML='';k.forEach(c=>{const l=document.createElement('li');l.textContent=c.county;if(c.rural)l.className='r';$('picks').append(l)})};
 $('nC').oninput=$('nR').oninput=draw;draw();$('cinfo').textContent='Select a county to see its numbers. Dark blue counties are picked. Lighter blue ones are picked and rural.'}

if($('src')){const T=D.cost.tables;[['Census person records, every state, 2024','National estimate',D.summary.people_read],['Young children in PA and CT, 2024','Who qualifies, by age and income',T.child],['Census replicate weights','Survey error',T.child_weight],['USDA monthly WIC files','Enrollment and food cost',T.wic_month],['USDA yearly WIC files','Cross-check',T.wic_year],['Census and labor data by county, 2010 to 2024','SNAP study',T.county_year],['Pennsylvania county WIC reports, 72 months','County planner',D.countySummary.rows],['Survey of state WIC offices, 2025 to 2026','Which states do outreach',51],['Links on 53 public pages','Link check',T.link_check]].forEach(r=>{const t=$('src').insertRow();t.innerHTML=`<td>${r[0]}</td><td>${r[1]}</td><td class="n">${N(r[2])}</td>`});}

// Links to sections of the old one-page version
const MOVED={'#planner':'counties.html','#trial':'action.html#trial','#method':'methods.html','#missing':'children.html','#listed':'children.html#listed'};
if($('rows')&&MOVED[location.hash])location.replace(MOVED[location.hash]);
