import apscheduler.schedulers.blocking
import notch
import os
import psycopg2.extras
import requests
import signal
import sys

log = notch.make_log('rfpio_api.get_answers')


def upsert_answers(cur, answer_records):
    sql = '''
        insert into rfpio_answers (
            id, company_id, question, tags, used_count, content_score, star_rating,
            updated_date, updated_by, status, last_used_date, reviewed, needs_review,
            review_flag, review_status
        ) values (
            %(id)s, %(company_id)s, %(question)s, %(tags)s, %(used_count)s, %(content_score)s, %(star_rating)s,
            %(updated_date)s, %(updated_by)s, %(status)s, %(last_used_date)s, %(reviewed)s, %(needs_review)s,
            %(review_flag)s, %(review_status)s
        ) on conflict (id) do update set
            company_id = %(company_id)s, question = %(question)s, tags = %(tags)s, used_count = %(used_count)s,
            content_score = %(content_score)s, star_rating = %(star_rating)s, updated_date = %(updated_date)s,
            updated_by = %(updated_by)s, status = %(status)s, last_used_date = %(last_used_date)s,
            reviewed = %(reviewed)s, needs_review = %(needs_review)s, review_flag = %(review_flag)s,
            review_status = %(review_status)s
    '''
    psycopg2.extras.execute_batch(cur, sql, answer_records)


def get_answers(s: requests.Session):
    url = 'https://app.rfpio.com/rfpserver/ext/v1/answer-lib/search'
    json = {
        'limit': 50,
        'metadata': True
    }
    cursor = None
    while True:
        response = s.post(url, json=json)
        response.raise_for_status()
        payload = response.json()
        yield from payload.get('results', {})
        new_cursor = payload.get('nextCursorMark')
        if new_cursor == cursor:
            log.info('Duplicate cursor, quitting...')
            break
        cursor = new_cursor
        if cursor:
            log.debug(f'Cursor is now {cursor}')
            json.update({
                'cursor': cursor
            })
        else:
            break


def main_job(repeat_interval_hours: int = None):
    log.info('Running the main job')
    cnx = psycopg2.connect(os.getenv('DB'), cursor_factory=psycopg2.extras.DictCursor)

    token = os.getenv('RFPIO_TOKEN')
    s = requests.Session()
    s.headers.update({
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json'
    })

    count = 0

    answer_records = []

    for answer in get_answers(s):
        answer_id = answer.get('id')
        log.debug(f'Found answer {answer_id}')
        answer_records.append({
            'id': answer_id,
            'company_id': answer.get('companyId'),
            'question': answer.get('question'),
            'tags': ' / '.join(answer.get('tags', [])),
            'used_count': answer.get('numUsed'),
            'content_score': answer.get('contentScore'),
            'star_rating': answer.get('starRating'),
            'updated_date': answer.get('updateDate'),
            'updated_by': answer.get('updateBy'),
            'status': answer.get('status'),
            'last_used_date': answer.get('lastUsedDate'),
            'reviewed': answer.get('reviewed'),
            'needs_review': answer.get('needReview'),
            'review_flag': answer.get('reviewFlag'),
            'review_status': answer.get('reviewStatus')
        })
        count += 1
        if len(answer_records) > 99:
            log.info(f'Found {count} answers so far')
            with cnx:
                with cnx.cursor() as cur:
                    upsert_answers(cur, answer_records)
            answer_records = []
    if answer_records:
        with cnx:
            with cnx.cursor() as cur:
                upsert_answers(cur, answer_records)
    cnx.close()
    log.info(f'Found {count} total')
    if repeat_interval_hours:
        repeat_message = f'see you again in {repeat_interval_hours} hours'
    else:
        repeat_message = 'quitting'
    log.info(f'Main job complete, {repeat_message}')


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
