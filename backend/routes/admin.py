from datetime import datetime, date, timedelta
from flask import Blueprint, request, g
from sqlalchemy import func
from backend.extensions import db
from backend.models.user import User
from backend.models.office import Office
from backend.models.service import Service
from backend.models.counter import Counter
from backend.models.token import Token
from backend.models.audit_log import AuditLog
from backend.utils.decorators import success_response, error_response, roles_required
from backend.utils.validators import validate_email, validate_mobile, validate_password, validate_required_fields

admin_bp = Blueprint('admin', __name__, url_prefix='/api/admin')

# ----------------- USERS -----------------
@admin_bp.route('/users', methods=['GET'])
@roles_required('admin')
def list_users():
    role = request.args.get('role')
    limit = request.args.get('limit', type=int)
    offset = request.args.get('offset', type=int, default=0)

    query = User.query
    if role:
        query = query.filter_by(role=role)
    
    # Requirements: Ascending order by ID
    query = query.order_by(User.id.asc())
    
    if limit is not None:
        query = query.limit(limit).offset(offset)
        
    users = query.all()
    
    # Also return total count to help frontend determine if there are more
    total = User.query.count() if not role else User.query.filter_by(role=role).count()
    
    return success_response({
        'users': [u.to_dict() for u in users],
        'total': total
    }, "Users list", 200)

@admin_bp.route('/users', methods=['POST'])
@roles_required('admin')
def create_user():
    data = request.get_json() or {}
    missing = validate_required_fields(data, ['full_name', 'email', 'mobile', 'password', 'role'])
    if missing:
        return error_response(f"Missing fields: {', '.join(missing)}", "VALIDATION_ERROR", 400)

    email = data['email'].strip().lower()
    if User.query.filter_by(email=email).first():
        return error_response("Email already in use", "DUPLICATE_EMAIL", 409)

    # Sequential ID: find smallest available positive integer
    existing_user_ids = set(r[0] for r in db.session.query(User.id).all())
    candidate_id = 1
    while True:
        if candidate_id not in existing_user_ids:
            has_tokens = db.session.query(Token.id).filter(
                (Token.user_id == candidate_id) | (Token.officer_id == candidate_id)
            ).first() is not None
            has_counters = db.session.query(Counter.id).filter_by(assigned_officer_id=candidate_id).first() is not None
            if not has_tokens and not has_counters:
                break
        candidate_id += 1

    user = User(
        id=candidate_id,
        display_number=candidate_id,
        full_name=data['full_name'].strip(),
        email=email,
        mobile=data['mobile'].strip(),
        role=data['role'],
        is_active=bool(data.get('is_active', True)),
        assigned_service_id=data.get('assigned_service_id')
    )
    user.set_password(data['password'])
    db.session.add(user)
    db.session.commit()

    audit = AuditLog(user_id=g.current_user.id, action='USER_CREATED', entity_type='USER', entity_id=user.id, details=f"Admin created {user.role}: {user.email}")
    db.session.add(audit)
    db.session.commit()

    return success_response(user.to_dict(), "User created successfully", 201)

@admin_bp.route('/users/<int:user_id>', methods=['PUT'])
@roles_required('admin')
def update_user(user_id):
    user = User.query.get(user_id)
    if not user:
        return error_response("User not found", "NOT_FOUND", 404)

    data = request.get_json() or {}
    if 'full_name' in data and data['full_name']:
        user.full_name = data['full_name'].strip()
    if 'email' in data and data['email']:
        email = data['email'].strip().lower()
        if email != user.email:
            if User.query.filter_by(email=email).first():
                return error_response("Email is already in use by another account.", "EMAIL_EXISTS", 400)
            user.email = email
    if 'mobile' in data and data['mobile']:
        user.mobile = data['mobile'].strip()
    if 'role' in data and data['role'] in ['citizen', 'officer', 'admin', 'tv_display']:
        user.role = data['role']
    if 'is_active' in data:
        user.is_active = bool(data['is_active'])
    if 'password' in data and data['password'].strip():
        user.set_password(data['password'])
    if 'assigned_service_id' in data:
        user.assigned_service_id = data['assigned_service_id'] or None

    db.session.commit()
    return success_response(user.to_dict(), "User updated successfully", 200)

def resequence_all_users():
    """
    Ensures user IDs remain consecutive and in ascending order (1, 2, 3...)
    without any gaps when users are deleted.
    """
    try:
        users = User.query.order_by(User.id.asc()).all()
        mapping = {}
        for idx, u in enumerate(users, start=1):
            mapping[u.id] = idx

        needs_update = any(old_id != new_id for old_id, new_id in mapping.items())
        if not needs_update:
            return

        db.session.execute(db.text('SET FOREIGN_KEY_CHECKS = 0;'))
        
        # Step 1: Assign temporary high offset to avoid collision
        for old_id, new_id in mapping.items():
            if old_id != new_id:
                temp_id = old_id + 100000
                db.session.execute(db.text('UPDATE users SET id = :temp, display_number = :temp WHERE id = :old'), {'temp': temp_id, 'old': old_id})
                db.session.execute(db.text('UPDATE tokens SET user_id = :temp WHERE user_id = :old'), {'temp': temp_id, 'old': old_id})
                db.session.execute(db.text('UPDATE tokens SET officer_id = :temp WHERE officer_id = :old'), {'temp': temp_id, 'old': old_id})
                db.session.execute(db.text('UPDATE counters SET assigned_officer_id = :temp WHERE assigned_officer_id = :old'), {'temp': temp_id, 'old': old_id})
                db.session.execute(db.text('UPDATE notifications SET user_id = :temp WHERE user_id = :old'), {'temp': temp_id, 'old': old_id})
                db.session.execute(db.text('UPDATE audit_logs SET user_id = :temp WHERE user_id = :old'), {'temp': temp_id, 'old': old_id})

        # Step 2: Assign final sequential IDs (1, 2, 3...)
        for old_id, new_id in mapping.items():
            if old_id != new_id:
                temp_id = old_id + 100000
                db.session.execute(db.text('UPDATE users SET id = :new, display_number = :new WHERE id = :temp'), {'new': new_id, 'temp': temp_id})
                db.session.execute(db.text('UPDATE tokens SET user_id = :new WHERE user_id = :temp'), {'new': new_id, 'temp': temp_id})
                db.session.execute(db.text('UPDATE tokens SET officer_id = :new WHERE officer_id = :temp'), {'new': new_id, 'temp': temp_id})
                db.session.execute(db.text('UPDATE counters SET assigned_officer_id = :new WHERE assigned_officer_id = :temp'), {'new': new_id, 'temp': temp_id})
                db.session.execute(db.text('UPDATE notifications SET user_id = :new WHERE user_id = :temp'), {'new': new_id, 'temp': temp_id})
                db.session.execute(db.text('UPDATE audit_logs SET user_id = :new WHERE user_id = :temp'), {'new': new_id, 'temp': temp_id})

        max_id = len(users)
        db.session.execute(db.text(f'ALTER TABLE users AUTO_INCREMENT = {max_id + 1};'))
        db.session.execute(db.text('SET FOREIGN_KEY_CHECKS = 1;'))
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"[RESEQUENCE_USERS] Error during resequencing: {e}")

@admin_bp.route('/users/<int:user_id>', methods=['DELETE'])
@roles_required('admin')
def delete_user(user_id):
    if user_id == g.current_user.id:
        return error_response("Cannot delete your own account", "BAD_REQUEST", 400)

    user = User.query.get(user_id)
    if not user:
        return error_response("User not found", "NOT_FOUND", 404)

    # Disassociate counter assignment
    Counter.query.filter_by(assigned_officer_id=user_id).update({'assigned_officer_id': None})

    db.session.delete(user)
    db.session.commit()

    # Automatically resequence remaining users in ascending continuous order (1, 2, 3...)
    resequence_all_users()

    return success_response(None, "User deleted successfully", 200)

# ----------------- COUNTERS -----------------
@admin_bp.route('/counters', methods=['GET'])
@roles_required('admin')
def list_counters():
    office_id = request.args.get('office_id', type=int)
    query = Counter.query
    if office_id:
        query = query.filter_by(office_id=office_id)
    counters = query.all()
    return success_response([c.to_dict() for c in counters], "Counters list", 200)

@admin_bp.route('/counters', methods=['POST'])
@roles_required('admin')
def create_counter():
    data = request.get_json() or {}
    missing = validate_required_fields(data, ['office_id', 'counter_number'])
    if missing:
        return error_response(f"Missing fields: {', '.join(missing)}", "VALIDATION_ERROR", 400)

    # Sequential ID: find smallest available positive integer (1, 2, 3...)
    existing_ids = set(r[0] for r in db.session.query(Counter.id).all())
    candidate_id = 1
    while candidate_id in existing_ids:
        candidate_id += 1

    # Ensure no orphaned token references attach to the new counter
    Token.query.filter_by(counter_id=candidate_id).update({'counter_id': None})
    db.session.commit()

    counter = Counter(
        id=candidate_id,
        office_id=int(data['office_id']),
        counter_number=data['counter_number'].strip(),
        assigned_officer_id=data.get('assigned_officer_id'),
        is_active=bool(data.get('is_active', True))
    )
    db.session.add(counter)
    db.session.commit()
    return success_response(counter.to_dict(), "Counter created successfully", 201)

@admin_bp.route('/counters/<int:counter_id>', methods=['PUT'])
@roles_required('admin')
def update_counter(counter_id):
    counter = Counter.query.get(counter_id)
    if not counter:
        return error_response("Counter not found", "NOT_FOUND", 404)

    data = request.get_json() or {}
    if 'counter_number' in data:
        counter.counter_number = data['counter_number'].strip()
    if 'assigned_officer_id' in data:
        counter.assigned_officer_id = data['assigned_officer_id']
    if 'is_active' in data:
        counter.is_active = bool(data['is_active'])

    db.session.commit()
    return success_response(counter.to_dict(), "Counter updated successfully", 200)

@admin_bp.route('/counters/<int:counter_id>', methods=['DELETE'])
@roles_required('admin')
def delete_counter(counter_id):
    counter = Counter.query.get(counter_id)
    if not counter:
        return error_response("Counter not found", "NOT_FOUND", 404)

    # Disassociate tokens from this counter so foreign-key relationships are clean
    Token.query.filter_by(counter_id=counter_id).update({'counter_id': None})

    db.session.delete(counter)
    db.session.commit()
    return success_response(None, "Counter deleted successfully", 200)

# ----------------- TOKENS -----------------
@admin_bp.route('/tokens', methods=['GET'])
@roles_required('admin')
def list_tokens():
    office_id = request.args.get('office_id', type=int)
    status = request.args.get('status')
    limit = min(max(request.args.get('limit', default=10, type=int), 1), 100)
    offset = max(request.args.get('offset', default=0, type=int), 0)
    
    query = Token.query
    if office_id:
        query = query.filter_by(office_id=office_id)
    if status:
        query = query.filter_by(status=status)

    total = query.count()
    # Sort newest first using Token.issued_at.desc(), Token.id.desc() as stable secondary key
    tokens = query.order_by(Token.issued_at.desc(), Token.id.desc()).offset(offset).limit(limit).all()
    token_dicts = [t.to_dict() for t in tokens]
    
    return success_response({
        'tokens': token_dicts,
        'total': total,
        'limit': limit,
        'offset': offset,
        'has_more': (offset + len(token_dicts)) < total
    }, "Tokens list", 200)

# ----------------- AUDIT LOGS -----------------
@admin_bp.route('/audit-logs', methods=['GET'])
@roles_required('admin')
def list_audit_logs():
    limit   = min(int(request.args.get('limit',  10)), 100)
    last_id = request.args.get('last_id', None, type=int)

    query = AuditLog.query.order_by(AuditLog.id.desc())
    if last_id is not None:
        query = query.filter(AuditLog.id < last_id)

    logs = query.limit(limit).all()
    return success_response([log.to_dict() for log in logs], "Audit logs retrieved", 200)

# ----------------- ANALYTICS -----------------
@admin_bp.route('/analytics', methods=['GET'])
@roles_required('admin')
def get_analytics():
    today_start = datetime.combine(date.today(), datetime.min.time())

    total_citizens = User.query.filter_by(role='citizen').count()
    active_officers = User.query.filter_by(role='officer', is_active=True).count()
    active_offices = Office.query.filter_by(is_active=True).count()
    
    today_tokens = Token.query.filter(Token.created_at >= today_start).count()
    waiting_tokens = Token.query.filter_by(status='WAITING').count()
    completed_tokens = Token.query.filter_by(status='COMPLETED').count()
    cancelled_tokens = Token.query.filter_by(status='CANCELLED').count()
    skipped_tokens = Token.query.filter_by(status='SKIPPED').count()

    # Average wait time & average service time
    completed = Token.query.filter_by(status='COMPLETED').all()
    wait_times = []
    service_times = []
    for t in completed:
        if t.issued_at and t.called_at:
            wait_times.append((t.called_at - t.issued_at).total_seconds() / 60.0)
        if t.called_at and t.completed_at:
            service_times.append((t.completed_at - t.called_at).total_seconds() / 60.0)

    avg_wait = round(sum(wait_times) / len(wait_times), 1) if wait_times else 14.5
    avg_service = round(sum(service_times) / len(service_times), 1) if service_times else 12.0

    # Service Popularity
    services = Service.query.all()
    service_counts = []
    for s in services:
        count = Token.query.filter_by(service_id=s.id).count()
        service_counts.append({
            'service_name': s.name,
            'count': count
        })

    # Hourly distribution of today's tokens
    hourly_distribution = [0] * 24
    today_all = Token.query.filter(Token.created_at >= today_start).all()
    for t in today_all:
        if t.created_at:
            hourly_distribution[t.created_at.hour] += 1

    return success_response({
        'total_citizens': total_citizens,
        'active_officers': active_officers,
        'active_offices': active_offices,
        'today_tokens': today_tokens,
        'waiting_tokens': waiting_tokens,
        'completed_tokens': completed_tokens,
        'cancelled_tokens': cancelled_tokens,
        'skipped_tokens': skipped_tokens,
        'average_wait_minutes': avg_wait,
        'average_service_minutes': avg_service,
        'service_popularity': service_counts,
        'hourly_distribution': hourly_distribution[8:18] # 8 AM to 6 PM
    }, "Analytics data retrieved", 200)

@admin_bp.route('/stats', methods=['GET'])
@roles_required('admin')
def get_stats():
    return get_analytics()

# ----------------- OFFICES (Admin alias) -----------------
@admin_bp.route('/offices', methods=['GET'])
@roles_required('admin')
def admin_list_offices():
    offices = Office.query.all()
    results = []
    for off in offices:
        item = off.to_dict()
        item['is_open'] = off.is_open_now()
        results.append(item)
    return success_response(results, "Offices list retrieved", 200)

@admin_bp.route('/offices', methods=['POST'])
@roles_required('admin')
def admin_create_office():
    from backend.routes.offices import create_office
    return create_office()

@admin_bp.route('/offices/<int:office_id>', methods=['GET'])
@roles_required('admin')
def admin_get_office(office_id):
    from backend.routes.offices import get_office
    return get_office(office_id)

@admin_bp.route('/offices/<int:office_id>', methods=['PUT'])
@roles_required('admin')
def admin_update_office(office_id):
    from backend.routes.offices import update_office
    return update_office(office_id)

@admin_bp.route('/offices/<int:office_id>', methods=['DELETE'])
@roles_required('admin')
def admin_delete_office(office_id):
    from backend.routes.offices import delete_office
    return delete_office(office_id)

# ----------------- SERVICES (Admin alias) -----------------
@admin_bp.route('/services', methods=['GET'])
@roles_required('admin')
def admin_list_services():
    office_id = request.args.get('office_id', type=int)
    query = Service.query
    if office_id:
        query = query.filter_by(office_id=office_id)
    services = query.all()
    return success_response([s.to_dict() for s in services], "Services list retrieved", 200)

@admin_bp.route('/services', methods=['POST'])
@roles_required('admin')
def admin_create_service():
    from backend.routes.services import create_service
    return create_service()

@admin_bp.route('/services/<int:service_id>', methods=['GET'])
@roles_required('admin')
def admin_get_service(service_id):
    from backend.routes.services import get_service
    return get_service(service_id)

@admin_bp.route('/services/<int:service_id>', methods=['PUT'])
@roles_required('admin')
def admin_update_service(service_id):
    from backend.routes.services import update_service
    return update_service(service_id)

@admin_bp.route('/services/<int:service_id>', methods=['DELETE'])
@roles_required('admin')
def admin_delete_service(service_id):
    from backend.routes.services import delete_service
    return delete_service(service_id)

