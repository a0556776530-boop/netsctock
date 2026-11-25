from flask import Blueprint, render_template, redirect, url_for, flash, request, abort, g
from flask_login import login_required, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, SelectField, TextAreaField, SubmitField
from wtforms.validators import DataRequired, Optional, Length

from app.models.task import Task
from app.utils.mongo_helpers import get_or_404


def _user_photos():
    from app import cache
    from app.models.user import User
    photos = cache.get('_user_photos')
    if photos is None:
        try:
            photos = {u.name: u.profile_photo
                      for u in User.objects.only('name', 'profile_photo')
                      if u.profile_photo}
        except Exception:
            photos = {}
        cache.set('_user_photos', photos, timeout=90)
    return photos

tasks_bp = Blueprint('tasks', __name__, url_prefix='/tasks')


class TaskForm(FlaskForm):
    title         = StringField('Task Title',   validators=[DataRequired(), Length(max=255)])
    assignee_name = StringField('Assigned To',  validators=[Optional(), Length(max=200)])
    status        = SelectField('Status', choices=[
        ('in_progress', 'In Progress'), ('done', 'Done'),
    ])
    notes  = TextAreaField('Notes', validators=[Optional()])
    submit = SubmitField('Save Task')


@tasks_bp.route('/')
@login_required
def list_tasks():
    sort  = request.args.get('sort', 'created_at')
    order = request.args.get('order', 'desc')

    qs = Task.objects(__raw__={'status': {'$in': ['pending', 'in_progress']}})

    sort_field = {'created_at': 'created_at', 'title': 'title'}.get(sort, 'created_at')
    qs = qs.order_by(sort_field if order == 'asc' else f'-{sort_field}')

    tasks = list(qs)
    return render_template(
        'tasks/list.html',
        tasks=tasks,
        sort=sort, order=order,
        user_photos=_user_photos(),
    )


@tasks_bp.route('/history')
@login_required
def history():
    tasks = list(Task.objects(status='done').order_by('-created_at'))
    return render_template('tasks/history.html', tasks=tasks, user_photos=_user_photos())


@tasks_bp.route('/new', methods=['GET', 'POST'])
@login_required
def new_task():
    if not current_user.can_edit:
        abort(403)
    t    = getattr(g, 't', {})
    form = TaskForm()
    form.status.choices = [
        ('in_progress', t.get('task_status_in_progress', 'In Progress')),
        ('done',        t.get('task_status_done', 'Done')),
    ]

    if form.validate_on_submit():
        task = Task(
            title=form.title.data.strip(),
            assignee_name=(form.assignee_name.data or '').strip() or None,
            status=form.status.data,
            notes=(form.notes.data or '').strip() or None,
        )
        task.save()
        from app.utils.activity import log_activity
        log_activity('task_created', task.title, current_user)
        flash(t.get('flash_task_created', 'Task created successfully.'), 'success')
        return redirect(url_for('tasks.list_tasks'))

    return render_template('tasks/form.html', form=form, task=None,
                           title=t.get('form_title_new_task', 'New Task'))


@tasks_bp.route('/<id>/edit', methods=['GET', 'POST'])
@login_required
def edit(id):
    if not current_user.can_edit:
        abort(403)
    t    = getattr(g, 't', {})
    task = get_or_404(Task, id)
    form = TaskForm()
    form.status.choices = [
        ('in_progress', t.get('task_status_in_progress', 'In Progress')),
        ('done',        t.get('task_status_done', 'Done')),
    ]

    if request.method == 'GET':
        form.title.data         = task.title
        form.assignee_name.data = task.assignee_name or ''
        form.status.data        = task.status if task.status in ('in_progress', 'done') else 'in_progress'
        form.notes.data         = task.notes or ''

    if form.validate_on_submit():
        task.title         = form.title.data.strip()
        task.assignee_name = (form.assignee_name.data or '').strip() or None
        task.status        = form.status.data
        task.notes         = (form.notes.data or '').strip() or None
        task.save()
        flash(t.get('flash_task_updated', 'Task updated successfully.'), 'success')
        return redirect(url_for('tasks.list_tasks'))

    return render_template('tasks/form.html', form=form, task=task,
                           title=t.get('form_title_edit_task', 'Edit Task'))


@tasks_bp.route('/<id>/done', methods=['POST'])
@login_required
def mark_done(id):
    if not current_user.can_edit:
        abort(403)
    task = get_or_404(Task, id)
    task.status = 'done'
    task.save()
    flash(f'"{task.title}" marked as done.', 'success')
    from urllib.parse import urlparse
    ref = request.referrer or ''
    safe_ref = urlparse(ref).path or url_for('tasks.list_tasks')
    return redirect(safe_ref)


@tasks_bp.route('/bulk-done', methods=['POST'])
@login_required
def bulk_done():
    if not current_user.can_edit:
        abort(403)
    from bson import ObjectId
    from bson.errors import InvalidId
    ids = []
    for raw in request.form.getlist('ids')[:5000]:
        try:
            ids.append(ObjectId(raw))
        except InvalidId:
            continue
    if ids:
        count = Task.objects(id__in=ids, status__ne='done').update(set__status='done')
        flash(f'{count} task(s) marked as done.', 'success')
    return redirect(url_for('tasks.list_tasks'))


@tasks_bp.route('/<id>/reopen', methods=['POST'])
@login_required
def reopen(id):
    if not current_user.can_edit:
        abort(403)
    task = get_or_404(Task, id)
    task.status = 'in_progress'
    task.save()
    flash(f'"{task.title}" reopened.', 'info')
    from urllib.parse import urlparse
    ref = request.referrer or ''
    safe_ref = urlparse(ref).path or url_for('tasks.list_tasks')
    return redirect(safe_ref)


@tasks_bp.route('/<id>/delete', methods=['POST'])
@login_required
def delete(id):
    if not current_user.is_admin:
        abort(403)
    task = get_or_404(Task, id)
    title = task.title
    task.delete()
    flash(f'המשימה "{title}" נמחקה.' if getattr(g, 'lang', 'he') == 'he' else f'Task "{title}" deleted.', 'warning')
    return redirect(url_for('tasks.list_tasks'))
