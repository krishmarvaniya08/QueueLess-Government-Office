from flask import Blueprint, request, session, g
from werkzeug.security import generate_password_hash
from backend.extensions import db
from backend.models.user import User
from backend.models.token import Token
from backend.models.counter import Counter
from backend.models.audit_log import AuditLog
from backend.utils.auth import generate_auth_token
from backend.utils.validators import (
    validate_email,
    validate_mobile,
    validate_password,
    validate_pincode,
    validate_required_fields
)
from backend.utils.decorators import success_response, error_response, login_required
import logging

logger = logging.getLogger(__name__)

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')

# ------------------------------------------------------------------ #
#  Direct Citizen Registration (No OTP)
# ------------------------------------------------------------------ #

@auth_bp.route('/register', methods=['POST'])
def register():
    """
    Direct Citizen Registration without OTP.
    Validates name, email, mobile, address, pin_code, city, state, password.
    """
    data = request.get_json() or {}
    required_fields = ['full_name', 'email', 'mobile', 'password']
    missing = validate_required_fields(data, required_fields)
    if missing:
        return error_response(f"Missing required fields: {', '.join(missing)}", "VALIDATION_ERROR", 400)

    full_name        = data['full_name'].strip()
    email            = data['email'].strip().lower()
    mobile           = data['mobile'].strip()
    address          = (data.get('address') or '').strip()
    pin_code         = (data.get('pin_code') or '').strip()
    city             = (data.get('city') or '').strip()
    state            = (data.get('state') or '').strip()
    password         = data['password']
    confirm_password = data.get('confirm_password') or password

    if not full_name:
        return error_response("Full Name is required.", "INVALID_NAME", 400)

    if password != confirm_password:
        return error_response("Passwords do not match.", "PASSWORD_MISMATCH", 400)

    if not validate_email(email):
        return error_response(
            "Please enter a valid email address.",
            "INVALID_EMAIL", 400
        )

    if not validate_mobile(mobile):
        return error_response(
            "Please enter a valid 10-digit Indian mobile number starting with 6, 7, 8, or 9.",
            "INVALID_MOBILE", 400
        )

    if pin_code and not validate_pincode(pin_code):
        return error_response(
            "Please enter a valid 6-digit Indian PIN code.",
            "INVALID_PINCODE", 400
        )

    is_valid_pw, pw_err = validate_password(password)
    if not is_valid_pw:
        return error_response(pw_err, "WEAK_PASSWORD", 400)

    if User.query.filter_by(email=email).first():
        return error_response("This email address is already registered.", "EMAIL_EXISTS", 409)

    if User.query.filter_by(mobile=mobile).first():
        return error_response("This mobile number is already registered.", "MOBILE_EXISTS", 409)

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
        id             = candidate_id,
        display_number = candidate_id,
        full_name      = full_name,
        email          = email,
        mobile         = mobile,
        address        = address or None,
        pin_code       = pin_code or None,
        city           = city or None,
        state          = state or None,
        role           = 'citizen',
        is_active      = True,
    )
    user.set_password(password)

    db.session.add(user)
    db.session.flush()

    audit = AuditLog(
        user_id     = user.id,
        action      = 'USER_REGISTER',
        entity_type = 'USER',
        entity_id   = user.id,
        details     = f"Citizen {user.email} registered successfully."
    )
    db.session.add(audit)
    db.session.commit()

    token = generate_auth_token(user.id, user.role)
    return success_response({
        'token': token,
        'user': user.to_dict()
    }, "Citizen registration completed successfully!", 201)

# ------------------------------------------------------------------ #
#  Login
# ------------------------------------------------------------------ #

@auth_bp.route('/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    missing = validate_required_fields(data, ['email', 'password'])
    if missing:
        return error_response(f"Missing required fields: {', '.join(missing)}", "VALIDATION_ERROR", 400)

    email    = data['email'].strip().lower()
    password = data['password']

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return error_response("Invalid email or password.", "INVALID_CREDENTIALS", 401)

    if not user.is_active:
        return error_response(
            "Your account has been deactivated. Please contact the administrator.",
            "ACCOUNT_INACTIVE", 403
        )

    token = generate_auth_token(user.id, user.role)
    session['user_id'] = user.id

    audit = AuditLog(
        user_id=user.id, action='LOGIN', entity_type='USER',
        entity_id=user.id, details=f"User {user.email} logged in."
    )
    db.session.add(audit)
    db.session.commit()

    return success_response({'token': token, 'user': user.to_dict()}, "Login successful.", 200)

# ------------------------------------------------------------------ #
#  Logout
# ------------------------------------------------------------------ #

@auth_bp.route('/logout', methods=['POST'])
def logout():
    user_id = session.get('user_id')
    if user_id:
        audit = AuditLog(
            user_id=user_id, action='LOGOUT', entity_type='USER',
            entity_id=user_id, details="User logged out."
        )
        db.session.add(audit)
        db.session.commit()
    session.clear()
    return success_response(None, "Successfully logged out.", 200)

# ------------------------------------------------------------------ #
#  Current user
# ------------------------------------------------------------------ #

@auth_bp.route('/me', methods=['GET'])
@login_required
def get_current_user():
    user_dict = g.current_user.to_dict()
    if g.current_user.role == 'officer':
        counter = g.current_user.assigned_counters.first()
        user_dict['assigned_counter'] = counter.to_dict() if counter else None
    return success_response(user_dict, "Current user profile fetched.", 200)

@auth_bp.route('/me', methods=['PUT'])
@login_required
def update_current_user():
    data = request.get_json() or {}
    user = g.current_user
    
    if 'full_name' in data and data['full_name'].strip():
        user.full_name = data['full_name'].strip()
    if 'mobile' in data and data['mobile'].strip():
        user.mobile = data['mobile'].strip()
    if 'email' in data and data['email'].strip():
        user.email = data['email'].strip()
    if 'address' in data:
        user.address = data['address'].strip() if data['address'] else None
    if 'pin_code' in data:
        user.pin_code = data['pin_code'].strip() if data['pin_code'] else None
    if 'city' in data:
        user.city = data['city'].strip() if data['city'] else None
    if 'state' in data:
        user.state = data['state'].strip() if data['state'] else None

    db.session.commit()
    return success_response(user.to_dict(), "Profile updated successfully.", 200)
