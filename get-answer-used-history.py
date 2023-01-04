import apscheduler.schedulers.blocking
import argparse
import notch
import os
import psycopg2.extras
import requests
import signal
import sys

log = notch.make_log('rfpio_api.get_answer_used_history')


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument('answer_id')
    return parser.parse_args()


def pre_sync(cur, answer_id: str):
    sql = '''
        update rfpio_answer_used_history
        set _etl_synced = false
        where answer_id = %(answer_id)s
    '''
    params = {
        'answer_id': answer_id,
    }
    cur.execute(sql, params)


def post_sync(cur, answer_id: str):
    sql = '''
        delete from rfpio_answer_used_history
        where answer_id = %(answer_id)s and _etl_synced is false    
    '''
    params = {
        'answer_id': answer_id,
    }
    cur.execute(sql, params)


def upsert_records(cur, records: list):
    sql = '''
        insert into rfpio_answer_used_history (
            id, answer_id, question_text, operation_used, project_name, company_id,
            project_id, partner_company, question_id, last_update_date, updated_by,
            adaptive_learn_processed, _etl_synced
        ) values (
            %(id)s, %(answer_id)s, %(question_text)s, %(operation_used)s, %(project_name)s, %(company_id)s,
            %(project_id)s, %(partner_company)s, %(question_id)s, %(last_update_date)s, %(updated_by)s,
            %(adaptive_learn_processed)s, true
        ) on conflict (id) do update set
            answer_id = %(answer_id)s, question_text = %(question_text)s, operation_used = %(operation_used)s,
            project_name = %(project_name)s, company_id = %(company_id)s, project_id = %(project_id)s,
            partner_company = %(partner_company)s, question_id = %(question_id)s,
            last_update_date = %(last_update_date)s, updated_by = %(updated_by)s,
            adaptive_learn_processed = %(adaptive_learn_processed)s, _etl_synced = true
    '''
    log.debug(f'Batch upsert {len(records)} records')
    psycopg2.extras.execute_batch(cur, sql, records)


def get_records(s: requests.Session, answer_id: str):
    url = 'https://app.rfpio.com/rfpserver/answer-lib/get-used-history'
    params = {
        'id': answer_id,
    }
    last_id = ''
    while True:
        response = s.get(url, params=params)
        response.raise_for_status()
        payload = response.json()
        if payload:
            for record in payload:
                last_id = record.get('id')
                log.debug(f'Found history record with id {last_id}')
                yield record
            params.update({'lastId': last_id})
        else:
            break


def main_job(repeat_interval_hours: int = None):
    log.info('Running the main job')

    args = parse_args()
    cnx = psycopg2.connect(os.getenv('DB'), cursor_factory=psycopg2.extras.DictCursor)

    token = os.getenv('RFPIO_TOKEN')
    s = requests.Session()
    s.headers.update({
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json'
    })
    s.cookies.set('pod_name', os.getenv('RFPIO_POD_NAME', 'us-west-01'))

    records = []
    for record in get_records(s, args.answer_id):
        records.append({
            'adaptive_learn_processed': record.get('adaptiveLearnProcessed'),
            'answer_id': record.get('answerId'),
            'company_id': record.get('companyId'),
            'id': record.get('id'),
            'last_update_date': record.get('lastUpdateDate'),
            'operation_used': record.get('operationUsed'),
            'partner_company': record.get('partnerCompany'),
            'project_id': record.get('projectId'),
            'project_name': record.get('projectName'),
            'question_id': record.get('questionId'),
            'question_text': record.get('questionText'),
            'updated_by': record.get('updatedBy'),
        })

    with cnx:
        with cnx.cursor() as cur:
            pre_sync(cur, args.answer_id)
            upsert_records(cur, records)
            post_sync(cur, args.answer_id)
    cnx.close()

    if repeat_interval_hours:
        repeat_message = f'see you again in {repeat_interval_hours} hour'
        if repeat_interval_hours > 1:
            repeat_message = f'{repeat_message}s'
    else:
        repeat_message = 'quitting'
    log.info(f'Main job complete, {repeat_message}')


def main():
    repeat = os.getenv('REPEAT', 'false').lower() in ('1', 'on', 'true', 'yes')
    if repeat:
        try:
            repeat_interval_hours = int(os.getenv('REPEAT_INTERVAL_HOURS', '24'))
        except ValueError:
            log.critical('REPEAT_INTERVAL_HOURS must be an integer greater than 0')
            return
        if repeat_interval_hours < 1:
            log.critical('REPEAT_INTERVAL_HOURS must be an integer greater than 0')
            return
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
