import requests
import time

base = 'http://127.0.0.1:5000'
s = requests.Session()

print('GET /')
r = s.get(base + '/')
print(r.status_code)

print('\nPOST /recommend')
r = s.post(base + '/recommend', json={'course':'BTech','branch':'CS','semester':'6','domain':'AI'})
print(r.status_code)
print(r.json())

print('\nPOST /select (first candidate)')
data = r.json()
c = data.get('candidates', [])[0]
r2 = s.post(base + '/select', json={'title': c['title'], 'content': c['content']})
print(r2.status_code, r2.json())

print('\nGET /history')
r3 = s.get(base + '/history')
print(r3.status_code, r3.json())

print('\nPOST /signup')
r4 = s.post(base + '/signup', json={'username':'smokeuser','password':'secret','full_name':'Smoke Test'})
print(r4.status_code, r4.json())

print('\nGET /history after signup')
r5 = s.get(base + '/history')
print(r5.status_code, r5.json())

print('\nGET /logout')
r6 = s.get(base + '/logout')
print(r6.status_code)

print('\nPOST /login wrong')
r7 = s.post(base + '/login', json={'username':'smokeuser','password':'wrong'})
print(r7.status_code, r7.json())

print('\nPOST /login correct')
r8 = s.post(base + '/login', json={'username':'smokeuser','password':'secret'})
print(r8.status_code, r8.json())
