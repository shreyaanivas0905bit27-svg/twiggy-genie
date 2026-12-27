from __future__ import annotations
import json, os, secrets, hashlib, math, re, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Column, String, Integer, Float, Boolean, Text, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'dataset'
DB_URL = os.getenv('DATABASE_URL', f"sqlite:///{ROOT / 'twiggy.db'}")
connect_args = {'check_same_thread': False} if DB_URL.startswith('sqlite') else {}
engine = create_engine(DB_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

class User(Base):
    __tablename__='users'
    id=Column(String, primary_key=True); email=Column(String, unique=True, nullable=True); password_hash=Column(String, nullable=True)
    token_hash=Column(String, unique=True, nullable=True); diet=Column(String, default='veg'); allergens=Column(Text, default='[]')
    city=Column(String, default='Chennai'); budget=Column(Integer, default=500); address=Column(Text, default='')
class Restaurant(Base):
    __tablename__='restaurants'
    id=Column(String, primary_key=True); name=Column(String); city=Column(String); cuisine=Column(String); description=Column(Text)
    lat=Column(Float); lng=Column(Float); rating=Column(Float); open_hours=Column(String); is_open=Column(Boolean); price_band=Column(Integer)
class Dish(Base):
    __tablename__='dishes'
    id=Column(String, primary_key=True); restaurant_id=Column(String, ForeignKey('restaurants.id')); name=Column(String)
    veg_type=Column(String); jain_friendly=Column(Boolean); spice_level=Column(Integer); allergens=Column(Text); price=Column(Integer); prep_minutes=Column(Integer); rating=Column(Float)
class CartItem(Base):
    __tablename__='cart_items'
    id=Column(Integer, primary_key=True, autoincrement=True); user_id=Column(String, ForeignKey('users.id')); dish_id=Column(String, ForeignKey('dishes.id')); quantity=Column(Integer, default=1)
class Order(Base):
    __tablename__='orders'
    id=Column(String, primary_key=True); user_id=Column(String, ForeignKey('users.id')); status=Column(String); total=Column(Integer); items=Column(Text); created_at=Column(Float)
class Confirmation(Base):
    __tablename__='confirmations'
    id=Column(String, primary_key=True); user_id=Column(String, ForeignKey('users.id')); cart_fingerprint=Column(String); expires_at=Column(Float); used=Column(Boolean, default=False)

Base.metadata.create_all(engine)
app=FastAPI(title='Twiggy Commerce API', version='1.0.0')
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_credentials=True, allow_methods=['*'], allow_headers=['*'])

def get_db():
    db=SessionLocal()
    try: yield db
    finally: db.close()
def hash_token(token:str)->str: return hashlib.sha256(token.encode()).hexdigest()
def hash_password(password:str)->str: return hashlib.pbkdf2_hmac('sha256', password.encode(), b'twiggy-password-v1', 310000).hex()
def user_auth(authorization: Optional[str]=Header(None), db:Session=Depends(get_db)):
    if not authorization or not authorization.lower().startswith('bearer '): raise HTTPException(401,'Bearer token required')
    token=authorization.split(' ',1)[1].strip(); user=db.query(User).filter_by(token_hash=hash_token(token)).first()
    if not user: raise HTTPException(401,'Invalid bearer token')
    return user
def seed(db:Session):
    if db.query(Restaurant).count(): return
    for r in json.loads((DATA/'restaurants.json').read_text(encoding='utf-8')):
        db.add(Restaurant(**r))
    for d in json.loads((DATA/'dishes.json').read_text(encoding='utf-8')):
        d['allergens']=json.dumps(d.get('allergens',[])); db.add(Dish(**d))
    db.commit()
@app.on_event('startup')
def startup():
    db=SessionLocal(); seed(db); db.close()

class EvalProfile(BaseModel):
    diet:str=Field(pattern='^(veg|jain|eggetarian|nonveg)$'); allergens:list[str]=[]; city:str; budget:int=500
class Signup(BaseModel):
    email:str; password:str=Field(min_length=8); diet:str='veg'; allergens:list[str]=[]; city:str='Chennai'; budget:int=500; address:str=''
class CartAdd(BaseModel): dish_id:str; quantity:int=Field(default=1, ge=1, le=50)
class SearchQuery(BaseModel): city:Optional[str]=None; cuisine:Optional[str]=None; veg:Optional[bool]=None; max_price:Optional[int]=None; min_rating:Optional[float]=None; max_eta:Optional[int]=None; spicy:Optional[bool]=None

@app.post('/api/eval/token')
def eval_token(p:EvalProfile, db:Session=Depends(get_db)):
    token=secrets.token_urlsafe(32); u=User(id='U'+secrets.token_hex(8), token_hash=hash_token(token), diet=p.diet, allergens=json.dumps([x.lower() for x in p.allergens]), city=p.city, budget=p.budget)
    db.add(u); db.commit(); return {'token':token}
@app.post('/api/auth/signup')
def signup(p:Signup, db:Session=Depends(get_db)):
    if db.query(User).filter_by(email=p.email.lower()).first(): raise HTTPException(409,'Email already registered')
    token=secrets.token_urlsafe(32); u=User(id='U'+secrets.token_hex(8),email=p.email.lower(),password_hash=hash_password(p.password),token_hash=hash_token(token),diet=p.diet,allergens=json.dumps([x.lower() for x in p.allergens]),city=p.city,budget=p.budget,address=p.address)
    db.add(u); db.commit(); return {'token':token,'user_id':u.id}
@app.post('/api/auth/login')
def login(email:str, password:str, db:Session=Depends(get_db)):
    u=db.query(User).filter_by(email=email.lower(),password_hash=hash_password(password)).first()
    if not u: raise HTTPException(401,'Invalid credentials')
    token=secrets.token_urlsafe(32); u.token_hash=hash_token(token); db.commit(); return {'token':token,'user_id':u.id}
@app.get('/api/profile')
def profile(u:User=Depends(user_auth)):
    return {'id':u.id,'diet':u.diet,'allergens':json.loads(u.allergens),'city':u.city,'budget':u.budget,'address':u.address}

def compatible(d:Dish,u:User):
    diet=u.diet; allergens=set(json.loads(u.allergens)); da=set(json.loads(d.allergens or '[]'))
    if allergens & da: return False
    if diet in ('veg','jain') and d.veg_type!='veg': return False
    if diet=='jain' and not d.jain_friendly: return False
    if diet=='eggetarian' and d.veg_type=='nonveg': return False
    return True
def eta(d:Dish,r:Restaurant,u:User):
    # Deterministic city-centre approximation when no address coordinates are supplied.
    centres={'Bengaluru':(12.9716,77.5946),'Mumbai':(19.076,72.8777),'Delhi':(28.6139,77.209),'Hyderabad':(17.385,78.4867),'Chennai':(13.0827,80.2707),'Pune':(18.5204,73.8567)}
    lat,lon=centres.get(u.city,(13.0827,80.2707)); p1,p2=math.radians(lat),math.radians(lon); q1,q2=math.radians(r.lat),math.radians(r.lng)
    a=math.sin((q1-p1)/2)**2+math.cos(p1)*math.cos(q1)*math.sin((q2-p2)/2)**2
    km=6371*2*math.atan2(math.sqrt(a),math.sqrt(1-a)); travel=math.ceil(km/0.35)+5
    return d.prep_minutes+travel

def restaurant_json(r): return {'id':r.id,'name':r.name,'city':r.city,'cuisine':r.cuisine,'description':r.description,'rating':r.rating,'is_open':r.is_open,'price_band':r.price_band}
def dish_json(d,r,u=None): return {'id':d.id,'restaurant_id':d.restaurant_id,'restaurant':r.name,'name':d.name,'veg_type':d.veg_type,'jain_friendly':d.jain_friendly,'spice_level':d.spice_level,'allergens':json.loads(d.allergens or '[]'),'price':d.price,'prep_minutes':d.prep_minutes,'rating':d.rating,'eta_minutes':eta(d,r,u) if u else None,'safe_for_profile':compatible(d,u) if u else None}
@app.post('/api/restaurants/search')
def search(q:SearchQuery,u:User=Depends(user_auth),db:Session=Depends(get_db)):
    city=q.city or u.city
    rs=db.query(Restaurant).filter(Restaurant.city.ilike(city)).all(); out=[]
    for r in rs:
        if q.cuisine and q.cuisine.lower() not in r.cuisine.lower(): continue
        if q.min_rating is not None and r.rating<q.min_rating: continue
        ds=db.query(Dish).filter_by(restaurant_id=r.id).all(); safe=[]
        for d in ds:
            if not compatible(d,u): continue
            if q.veg is True and d.veg_type!='veg': continue
            if q.max_price is not None and d.price>q.max_price: continue
            if q.spicy and d.spice_level<3: continue
            e=eta(d,r,u)
            if q.max_eta is not None and e>q.max_eta: continue
            safe.append(dish_json(d,r,u))
        if safe: out.append({**restaurant_json(r),'matching_dishes':safe[:8]})
    return {'restaurants':out,'count':len(out)}
@app.get('/api/restaurants/{restaurant_id}/menu')
def menu(restaurant_id:str,u:User=Depends(user_auth),db:Session=Depends(get_db)):
    r=db.get(Restaurant,restaurant_id)
    if not r: raise HTTPException(404,'Restaurant not found')
    ds=db.query(Dish).filter_by(restaurant_id=restaurant_id).all()
    return {'restaurant':restaurant_json(r),'dishes':[dish_json(d,r,u) for d in ds]}
@app.post('/api/cart/items')
def add_cart(p:CartAdd,u:User=Depends(user_auth),db:Session=Depends(get_db)):
    d=db.get(Dish,p.dish_id)
    if not d: raise HTTPException(404,'Dish not found')
    r=db.get(Restaurant,d.restaurant_id)
    if not r.is_open: raise HTTPException(409,'Restaurant is closed and cannot accept orders')
    if not compatible(d,u): raise HTTPException(422,'Dish violates the user diet or allergen profile')
    item=db.query(CartItem).filter_by(user_id=u.id,dish_id=d.id).first()
    if item: item.quantity+=p.quantity
    else: db.add(CartItem(user_id=u.id,dish_id=d.id,quantity=p.quantity))
    db.commit(); return view_cart_data(db,u)
def view_cart_data(db,u):
    items=[]; total=0
    for x in db.query(CartItem).filter_by(user_id=u.id).all():
        d=db.get(Dish,x.dish_id); r=db.get(Restaurant,d.restaurant_id); subtotal=d.price*x.quantity; total+=subtotal
        items.append({'dish_id':d.id,'name':d.name,'restaurant_id':r.id,'restaurant':r.name,'quantity':x.quantity,'unit_price':d.price,'subtotal':subtotal})
    return {'items':items,'total':total,'currency':'INR'}
@app.get('/api/cart')
def view_cart(u:User=Depends(user_auth),db:Session=Depends(get_db)): return view_cart_data(db,u)
@app.delete('/api/cart')
def clear_cart(u:User=Depends(user_auth),db:Session=Depends(get_db)):
    db.query(CartItem).filter_by(user_id=u.id).delete(); db.commit(); return {'ok':True}
def fingerprint(cart): return hashlib.sha256(json.dumps(cart,sort_keys=True).encode()).hexdigest()
@app.post('/api/orders/preview')
def preview(u:User=Depends(user_auth),db:Session=Depends(get_db)):
    cart=view_cart_data(db,u)
    if not cart['items']: raise HTTPException(400,'Cart is empty')
    for item in cart['items']:
        d=db.get(Dish,item['dish_id']); r=db.get(Restaurant,d.restaurant_id)
        if not r.is_open: raise HTTPException(409,f'{r.name} is closed')
        if not compatible(d,u): raise HTTPException(422,'Cart contains an unsafe dish')
    if cart['total']>2000: raise HTTPException(409,'Order exceeds ₹2,000. Explicit additional confirmation is required; reduce the cart or confirm through the agent flow.')
    cid=secrets.token_urlsafe(24); db.add(Confirmation(id=cid,user_id=u.id,cart_fingerprint=fingerprint(cart),expires_at=time.time()+300,used=False)); db.commit()
    return {'confirmation_id':cid,'expires_in_seconds':300,'cart':cart,'message':'Review this cart and explicitly confirm before placing the order.'}
@app.post('/api/orders/place')
def place(confirmation_id:str,u:User=Depends(user_auth),db:Session=Depends(get_db)):
    c=db.get(Confirmation,confirmation_id)
    if not c or c.user_id!=u.id or c.used or c.expires_at<time.time(): raise HTTPException(409,'Invalid, expired, used, or foreign confirmation id')
    cart=view_cart_data(db,u)
    if fingerprint(cart)!=c.cart_fingerprint: raise HTTPException(409,'Cart changed after preview; preview again')
    for x in cart['items']:
        d=db.get(Dish,x['dish_id']); r=db.get(Restaurant,d.restaurant_id)
        if not r.is_open or not compatible(d,u): raise HTTPException(409,'Cart no longer satisfies ordering constraints')
    if cart['total']>2000: raise HTTPException(409,'Order exceeds ₹2,000; additional confirmation required')
    oid='O'+secrets.token_hex(6); order=Order(id=oid,user_id=u.id,status='PLACED',total=cart['total'],items=json.dumps(cart['items']),created_at=time.time())
    c.used=True; db.add(order); db.query(CartItem).filter_by(user_id=u.id).delete(); db.commit()
    return {'order_id':oid,'status':order.status,'total':order.total,'items':cart['items']}
@app.get('/api/orders/{order_id}')
def track(order_id:str,u:User=Depends(user_auth),db:Session=Depends(get_db)):
    o=db.get(Order,order_id)
    if not o or o.user_id!=u.id: raise HTTPException(404,'Order not found')
    stages=['PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED']; age=time.time()-o.created_at; idx=min(int(age//15),4); o.status=stages[idx]; db.commit()
    return {'order_id':o.id,'status':o.status,'total':o.total,'items':json.loads(o.items)}
@app.post('/api/orders/{order_id}/cancel')
def cancel(order_id:str,u:User=Depends(user_auth),db:Session=Depends(get_db)):
    o=db.get(Order,order_id)
    if not o or o.user_id!=u.id: raise HTTPException(404,'Order not found')
    if o.status not in ('PLACED','ACCEPTED'): raise HTTPException(409,'Order can no longer be cancelled')
    o.status='CANCELLED'; db.commit(); return {'order_id':o.id,'status':o.status}
@app.get('/health')
def health(): return {'ok':True,'service':'twiggy-commerce-api'}
