"""Small API contract test. Run API separately, then pytest."""
import requests
BASE='http://127.0.0.1:8000'
def token(diet='veg',allergens=None,city='Chennai'):
    return requests.post(BASE+'/api/eval/token',json={'diet':diet,'allergens':allergens or [],'city':city,'budget':500}).json()['token']
def test_eval_token_and_profile():
    t=token(allergens=['peanut']); p=requests.get(BASE+'/api/profile',headers={'Authorization':'Bearer '+t}).json()
    assert p['diet']=='veg' and 'peanut' in p['allergens']
def test_allergen_rejected():
    t=token(allergens=['peanut']); h={'Authorization':'Bearer '+t}
    r=requests.post(BASE+'/api/cart/items',headers=h,json={'dish_id':'D0010','quantity':1})
    assert r.status_code==422
