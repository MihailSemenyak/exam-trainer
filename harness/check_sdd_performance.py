"""T-16 isolated database/namespace and dedicated one-worker HTTP benchmark process."""
import json
import subprocess

from sdd_runtime import ROOT, Runtime


def main():
    runtime = Runtime()
    with runtime.database("perf") as database:
        measured = json.loads(runtime.shell('''import json,os,platform,sys,time,statistics,math,subprocess,urllib.request
import django
from django.core.cache import cache
from django.db import connection
from django.test import Client,override_settings
from django.test.utils import CaptureQueriesContext
from learning.catalog import catalog_write
from learning.catalog_cache import cache_key,read_catalog
from learning.models import CatalogEpoch,LearningQuestion
from learning.services import save_subject,save_topic
def measure_sql():
    key=cache_key(CatalogEpoch.objects.get().revision)
    cache.delete(key)
    with override_settings(ALLOWED_HOSTS=['testserver']):
        client=Client()
        with CaptureQueriesContext(connection) as cold:
            assert client.get('/').status_code==200
        with CaptureQueriesContext(connection) as warm:
            assert client.get('/').status_code==200
    assert len(cold)==3 and len(warm)==1
    assert 'learning_catalogepoch' in warm[0]['sql']
    return {'cold':len(cold),'warm':len(warm),'cold_sql':[q['sql'] for q in cold],'warm_sql':[q['sql'] for q in warm]}
with catalog_write():
    subject=save_subject(title='Нагрузочный предмет')
    topics=[save_topic(subject_id=subject.pk,title='Тема 00')]
    LearningQuestion.objects.create(topic=topics[0],prompt='Вопрос 0',answer='Ответ')
small=measure_sql()
with catalog_write() as write:
    topics += [save_topic(subject_id=subject.pk,title=f'Тема {i:02}') for i in range(1,30)]
    LearningQuestion.objects.bulk_create([LearningQuestion(topic=topics[i%30],prompt=f'Вопрос {i}',answer='Ответ',position=i) for i in range(1,1000)])
    write.touch()
assert LearningQuestion.objects.count()==1000
large=measure_sql()
key=cache_key(CatalogEpoch.objects.get().revision)
server=subprocess.Popen([sys.executable,'-m','gunicorn','config.wsgi:application','--bind','127.0.0.1:8002','--workers','1','--access-logfile','/dev/null','--error-logfile','/dev/null'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
url='http://127.0.0.1:8002/'
try:
    ready=False
    for _ in range(100):
        try:
            with urllib.request.urlopen(url,timeout=2) as response:
                assert response.status==200
                ready=True
                break
        except OSError:
            time.sleep(.1)
    assert ready,'dedicated HTTP worker failed to start'
    series={}
    for mode in ['warm','cold']:
        times=[]
        for i in range(100):
            if mode=='cold':cache.delete(key)
            start=time.perf_counter_ns()
            with urllib.request.urlopen(url,timeout=10) as response:
                body=response.read()
                assert response.status==200 and 'Тема 29' in body.decode()
            times.append((time.perf_counter_ns()-start)/1e6)
        series[mode]={'requests':100,'median_ms':round(statistics.median(times),3),'p95_ms':round(sorted(times)[math.ceil(.95*len(times))-1],3),'min_ms':round(min(times),3),'max_ms':round(max(times),3),'samples_ms':[round(t,3) for t in times]}
finally:
    server.terminate()
    try:server.wait(timeout=10)
    except subprocess.TimeoutExpired:server.kill();server.wait(timeout=5)
    cache.delete(key)
with connection.cursor() as cursor:
    cursor.execute('SHOW server_version');postgres=cursor.fetchone()[0]
backend=cache._cache
valkey=backend.get_client(key).info('server')['redis_version']
print(json.dumps({'sql_1_topic_1_question':small,'sql_30_topics_1000_questions':large,'http':series,'environment':{'python':platform.python_version(),'django':django.get_version(),'postgresql':postgres,'valkey_redis_compat_version':valkey,'platform':platform.platform(),'workers':1,'concurrent_clients':1,'http_location':'loopback inside web container, dedicated Gunicorn process','database':'isolated temporary PostgreSQL database','cache':'unique namespace, TTL 60 seconds','resource_isolation':'uses existing SDD db/cache/web containers; host resources shared'}}))
''', database=database, namespace=database).splitlines()[-1])
    info = subprocess.run([runtime.docker, "info", "--format", "{{json .}}"], env=runtime.environment,
        capture_output=True, text=True, encoding="utf-8", check=True, timeout=30)
    docker = json.loads(info.stdout)
    measured["environment"]["docker"] = {key: docker.get(key) for key in ["ServerVersion", "NCPU", "MemTotal", "Architecture", "OperatingSystem"]}
    measured.update(task="T-16", result="PASS", temporary_database_removed=True, temporary_http_worker_stopped=True)
    (ROOT / "docs/evidence/sdd-t16-performance.json").write_text(json.dumps(measured, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({mode: {k: v for k, v in metrics.items() if k != "samples_ms"} for mode, metrics in measured["http"].items()}, indent=2))


if __name__ == "__main__":
    main()
