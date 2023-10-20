import apscheduler.schedulers.blocking
import datime
import notch
import os
import psycopg2.extras
import requests
import signal
import sys
import time

log = notch.make_log('rfpio_api.get_profiles')


def sync_prepare(cur):
    sql = '''
        update rfpio_profiles
        set _etl_synced = false
        where _etl_synced is true
    '''
    cur.execute(sql)


def batch_upsert_profiles(cur, records):
    sql = '''
        insert into rfpio_profiles (
            company_id, created_at, created_by, default_cover, description, document_count,
            document_viewed_count, download_count, entity, has_published_before, has_update, id,
            name, nda_access, note_description, note_title, primary_bu, project_count,
            project_viewed_count, request_access, search_name, shared_count, status, type,
            updated_at, updated_by, viewed_count, _etl_synced
        ) values (
            %(company_id)s, %(created_at)s, %(created_by)s, %(default_cover)s, %(description)s, %(document_count)s,
            %(document_viewed_count)s, %(download_count)s, %(entity)s, %(has_published_before)s, %(has_update)s, %(id)s,
            %(name)s, %(nda_access)s, %(note_description)s, %(note_title)s, %(primary_bu)s, %(project_count)s,
            %(project_viewed_count)s, %(request_access)s, %(search_name)s, %(shared_count)s, %(status)s, %(type)s,
            %(updated_at)s, %(updated_by)s, %(viewed_count)s, true
        ) on conflict (id) do update set
            company_id = excluded.company_id, created_at = excluded.created_at, created_by = excluded.created_by,
            default_cover = excluded.default_cover, description = excluded.description,
            document_count = excluded.document_count, document_viewed_count = excluded.document_viewed_count,
            download_count = excluded.download_count, entity = excluded.entity,
            has_published_before = excluded.has_published_before, has_update = excluded.has_update,
            name = excluded.name, nda_access = excluded.nda_access, note_description = excluded.note_description,
            note_title = excluded.note_title, primary_bu = excluded.primary_bu, project_count = excluded.project_count,
            project_viewed_count = excluded.project_viewed_count, request_access = excluded.request_access,
            search_name = excluded.search_name, shared_count = excluded.shared_count, status = excluded.status,
            type = excluded.type, updated_at = excluded.updated_at, updated_by = excluded.updated_by,
            viewed_count = excluded.viewed_count, _etl_synced = true
    '''
    psycopg2.extras.execute_batch(cur, sql, records)


def get_profiles():
    token = os.getenv('RFPIO_TOKEN')
    s = requests.Session()
    s.headers.update({
        'Authorization': f'Bearer {token}',
        'Cookie': 'pod_name=us-west-01'
    })

    url = 'https://app.rfpio.com/rfpserver/profiles/search'
    json_payload = {
        'limit': 100,
        'status': [
            'ACTIVE',
            'DRAFT',
            'IN_ACTIVE',
            'TRASH',
        ]
    }
    response = s.post(url, json=json_payload)
    response.raise_for_status()
    response_data = response.json()
    log.debug(f'response keys: {response_data.keys()}')
    total = sum(response_data.get('filterCount', {}).values())
    log.debug(f'API returned {total} records, limit is 100')
    for p in response_data.get('profiles', []):
        record = {
            'company_id': p.get('companyId'),
            'created_at': p.get('createdDate'),
            'created_by': p.get('createdBy'),
            'default_cover': p.get('defaultCover'),
            'description': p.get('description'),
            'document_count': p.get('documentCount'),
            'document_viewed_count': p.get('documentViewedCount'),
            'download_count': p.get('downloadCount'),
            'entity': p.get('entity'),
            'has_published_before': p.get('hasPublishedBefore'),
            'has_update': p.get('hasUpdate'),
            'id': p.get('id'),
            'name': p.get('name'),
            'nda_access': p.get('ndaAccess'),
            'note_description': p.get('profileNotes', {}).get('description'),
            'note_title': p.get('profileNotes', {}).get('title'),
            'primary_bu': p.get('primaryBU'),
            'project_count': p.get('projectCount'),
            'project_viewed_count': p.get('projectViewedCount'),
            'request_access': p.get('requestAccess'),
            'search_name': p.get('searchName'),
            'shared_count': p.get('sharedCount'),
            'status': p.get('status'),
            'type': p.get('type'),
            'updated_at': p.get('updatedDate'),
            'updated_by': p.get('updatedBy'),
            'viewed_count': p.get('viewedCount'),
        }
        yield record


def main_job(repeat_interval_hours: int = None):
    start = time.monotonic()
    log.info('Running the main job')

    profiles = list(get_profiles())

    cnx = psycopg2.connect(os.getenv('DB'), cursor_factory=psycopg2.extras.DictCursor)
    with cnx:
        with cnx.cursor() as cur:
            log.info(f'Saving {len(profiles)} profile records to database')
            sync_prepare(cur)
            batch_upsert_profiles(cur, profiles)

    if repeat_interval_hours:
        plural = '' if repeat_interval_hours == 1 else 's'
        repeat_message = f'see you again in {repeat_interval_hours} hour{plural}'
    else:
        repeat_message = 'quitting'
    duration = int(time.monotonic() - start)
    log.info(f'Main job complete in {datime.pretty_duration_short(duration)}, {repeat_message}')


def main():
    repeat = os.getenv('REPEAT', 'false').lower() in ('1', 'on', 'true', 'yes')
    if repeat:
        repeat_interval_hours = int(os.getenv('REPEAT_INTERVAL_HOURS', '24'))
        log.info(f'This job will repeat every {repeat_interval_hours} hours')
        log.info('Change this value by setting the REPEAT_INTERVAL_HOURS environment variable')
        scheduler = apscheduler.schedulers.blocking.BlockingScheduler()
        scheduler.add_job(main_job, 'interval', args=[repeat_interval_hours], hours=repeat_interval_hours)
        scheduler.add_job(main_job, args=[repeat_interval_hours])
        scheduler.start()
    else:
        main_job()


def handle_sigterm(_signal, _frame):
    sys.exit()


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, handle_sigterm)
    main()
