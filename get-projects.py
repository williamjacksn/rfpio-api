import apscheduler.schedulers.blocking
import datetime
import notch
import os
import psycopg2.extras
import requests
import signal
import sys

log = notch.make_log('rfpio_api.get_projects')


def upsert_projects(cur, project_records):
    sql = '''
        insert into rfpio_projects (
            project_id, project_name, client_name, status, project_type, stage,
            stage_comments, sf_opportunity_stage, project_value, created_date, due_date,
            completed_date, last_updated_date, project_owner, additional_primary_contacts,
            num_of_people, requester_email, signed_nda, region, sf_account_id,
            sf_opportunity_id, software_location, test_project_field, education_services_needed,
            list_of_products, ips_or_services_needed, num_sections, num_questions,
            num_not_answered, num_answer_library_used, num_manual, archived_date,
            project_owner_name, internal_id, company_id, sections_in_scope, created_at,
            archive_project_id
        ) values (
            %(project_id)s, %(project_name)s, %(client_name)s, %(status)s, %(project_type)s, %(stage)s,
            %(stage_comments)s, %(sf_opportunity_stage)s, %(project_value)s, %(created_date)s, %(due_date)s,
            %(completed_date)s, %(last_updated_date)s, %(project_owner)s, %(additional_primary_contacts)s,
            %(num_of_people)s, %(requester_email)s, %(signed_nda)s, %(region)s, %(sf_account_id)s,
            %(sf_opportunity_id)s, %(software_location)s, %(test_project_field)s, %(education_services_needed)s,
            %(list_of_products)s, %(ips_or_services_needed)s, %(num_sections)s, %(num_questions)s,
            %(num_not_answered)s, %(num_answer_library_used)s, %(num_manual)s, %(archived_date)s,
            %(project_owner_name)s, %(internal_id)s, %(company_id)s, %(sections_in_scope)s, %(created_at)s,
            %(archive_project_id)s
        ) on conflict (project_id) do update set
            project_name = %(project_name)s, client_name = %(client_name)s, status = %(status)s,
            project_type = %(project_type)s, stage = %(stage)s, stage_comments = %(stage_comments)s,
            sf_opportunity_stage = %(sf_opportunity_stage)s, project_value = %(project_value)s,
            created_date = %(created_date)s, due_date = %(due_date)s, completed_date = %(completed_date)s,
            last_updated_date = %(last_updated_date)s, project_owner = %(project_owner)s,
            additional_primary_contacts = %(additional_primary_contacts)s, num_of_people = %(num_of_people)s,
            requester_email = %(requester_email)s, signed_nda = %(signed_nda)s, region = %(region)s,
            sf_account_id = %(sf_account_id)s, sf_opportunity_id = %(sf_opportunity_id)s,
            software_location = %(software_location)s, test_project_field = %(test_project_field)s,
            education_services_needed = %(education_services_needed)s, list_of_products = %(list_of_products)s,
            ips_or_services_needed = %(ips_or_services_needed)s, num_sections = %(num_sections)s,
            num_questions = %(num_questions)s, num_not_answered = %(num_not_answered)s,
            num_answer_library_used = %(num_answer_library_used)s, num_manual = %(num_manual)s,
            archived_date = %(archived_date)s, project_owner_name = %(project_owner_name)s,
            internal_id = %(internal_id)s, company_id = %(company_id)s, sections_in_scope = %(sections_in_scope)s,
            created_at = %(created_at)s, archive_project_id = %(archive_project_id)s
    '''
    psycopg2.extras.execute_batch(cur, sql, project_records)


def save_projects(projects, user_list=None):
    if user_list is None:
        user_list = {}

    cnx = psycopg2.connect(os.getenv('DB'), cursor_factory=psycopg2.extras.DictCursor)

    project_records = []
    for p in projects:
        p_products = p.get('customFields', {}).get('listofproducts', [])
        if not isinstance(p_products, list):
            p_products = [p_products]
        created_at_aware = datetime.datetime.strptime(p.get('createdDate', ''), '%Y-%m-%d %H:%M:%S %z')
        created_at = created_at_aware.astimezone(datetime.timezone.utc)
        pd = {
            'additional_primary_contacts': ', '.join(p.get('additionalContacts', [])),
            'archive_project_id': p.get('archiveProjectId'),
            'archived_date': p.get('archivedDate', '')[:10],
            'client_name': p.get('issuerName'),
            'company_id': p.get('companyId'),
            'completed_date': p.get('respondedDate', '')[:10],
            'created_at': created_at,
            'created_date': p.get('createdDate', '')[:10],
            'due_date': p.get('dueDate', '')[:10],
            'education_services_needed': p.get('customFields', {}).get('infatraining'),
            'internal_id': p.get('id'),
            'ips_or_services_needed': p.get('customFields', {}).get('services_needed'),
            'last_updated_date': p.get('lastUpdateTs', '')[:10],
            'list_of_products': ', '.join(p_products),
            'num_answer_library_used': p.get('totalAnsweredUsingAL', 0),
            'num_manual': p.get('totalAnsweredCount', 0) - p.get('totalAnsweredUsingAL', 0),
            'num_not_answered': p.get('totalQuestionCount', 0) - p.get('totalAnsweredCount', 0),
            'num_of_people': len(p.get('teamMembers', [])),
            'num_questions': p.get('totalQuestionCount', 0),
            'num_sections': p.get('sectionCount', 0),
            'project_id': p.get('customFields', {}).get('project_id'),
            'project_name': p.get('name'),
            'project_owner': p.get('ownedBy'),
            'project_owner_name': user_list.get(p.get('ownedBy')),
            'project_type': p.get('rfpType'),
            'project_value': p.get('dealSize', 0),
            'region': ', '.join(p.get('customFields', {}).get('regionprojectlevel', [])),
            'requester_email': p.get('customFields', {}).get('useremailaddress'),
            'sections_in_scope': p.get('customFields', {}).get('projectdescription'),
            'sf_account_id': p.get('customFields', {}).get('accountid'),
            'sf_opportunity_id': p.get('customFields', {}).get('opportunityid'),
            'sf_opportunity_stage': ', '.join(p.get('category', [])),
            'signed_nda': ', '.join(p.get('customFields', {}).get('nda', [])),
            'software_location': p.get('customFields', {}).get('locationofsoftware'),
            'stage': p.get('projectStage', {}).get('stage'),
            'stage_comments': p.get('projectStage', {}).get('comments'),
            'status': p.get('status', '').replace('_', ' ').title(),
            'test_project_field': p.get('customFields', {}).get('test_project_field'),
        }
        if pd.get('archived_date') == '':
            pd.update({'archived_date': None})
        if pd.get('completed_date') == '':
            pd.update({'completed_date': None})
        if pd.get('project_id') is None:
            continue
        project_records.append(pd)

    with cnx:
        with cnx.cursor() as cur:
            log.info(f'Found {len(project_records)} project records')
            upsert_projects(cur, project_records)
    cnx.close()


def get_projects(token):
    projects = []
    s = requests.Session()

    rfpio_pod_name = os.getenv('RFPIO_POD_NAME', 'us-west-01')
    s.cookies.set('pod_name', rfpio_pod_name)

    count_url = 'https://app.rfpio.com/rfpserver/projects/respond/get-count'
    projects_url = 'https://app.rfpio.com/rfpserver/projects/respond/get-filtered-projects'
    headers = {
        'authorization': f'Bearer {token}'
    }
    count_resp = s.post(count_url, headers=headers, json={})
    if count_resp.status_code == 401:
        log.critical(f'Unauthorized. Is your RFPIO_TOKEN correct? ({token})')
        return projects
    for status, count in count_resp.json().items():
        payload = {
            'status': status,
            'limit': count,
            'query': {
                'pageNumber': 1,
                'sortBy': 'due_date',
                'sortingOrder': 1,
            },
        }
        log.debug(f'Attempt to get {count} projects with status {status}')
        resp = s.post(projects_url, headers=headers, json=payload)
        try:
            resp.raise_for_status()
            projects.extend(resp.json().get('projects'))
        except requests.exceptions.HTTPError as e:
            log.exception(e)
    return projects


def get_users(token) -> dict:
    users = {}
    s = requests.Session()

    rfpio_pod_name = os.getenv('RFPIO_POD_NAME', 'us-west-01')
    s.cookies.set('pod_name', rfpio_pod_name)

    users_url = 'https://app.rfpio.com/rfpserver/load/user-load-details'
    headers = {
        'authorization': f'Bearer {token}'
    }
    users_resp = s.get(users_url, headers=headers)
    users_resp.raise_for_status()
    for u in users_resp.json().get('userVOList').get('users'):
        username = u.get('userName')
        display_name = u.get('displayName')
        users.update({username: display_name})
    return users


def main_job(repeat_interval_minutes: int = None):
    log.info('Running the main job')
    token = os.getenv('RFPIO_TOKEN')
    user_list = get_users(token)
    projects = get_projects(token)
    save_projects(projects, user_list)
    if repeat_interval_minutes:
        repeat_message = f'see you again in {repeat_interval_minutes} minutes'
    else:
        repeat_message = 'quitting'
    log.info(f'Main job complete, {repeat_message}')


def main():
    repeat = os.getenv('REPEAT', 'false').lower() in ('1', 'on', 'true', 'yes')
    if repeat:
        repeat_interval_minutes = int(os.getenv('REPEAT_INTERVAL_MINUTES', '15'))
        log.info(f'This job will repeat every {repeat_interval_minutes} minutes')
        log.info('Change this value by setting the REPEAT_INTERVAL_MINUTES environment variable')
        scheduler = apscheduler.schedulers.blocking.BlockingScheduler()
        scheduler.add_job(main_job, 'interval', args=[repeat_interval_minutes], minutes=repeat_interval_minutes)
        scheduler.add_job(main_job, args=[repeat_interval_minutes])
        scheduler.start()
    else:
        main_job()


def handle_sigterm(_signal, _frame):
    sys.exit()


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, handle_sigterm)
    main()
