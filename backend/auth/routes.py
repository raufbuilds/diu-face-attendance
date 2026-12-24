import os
from flask import Blueprint, request, jsonify, current_app, session
from flask_bcrypt import Bcrypt
from pymongo.errors import PyMongoError
import time

auth_bp = Blueprint("auth", __name__)
bcrypt = Bcrypt()

@auth_bp.route('/api/signup', methods=['POST'])
def api_signup():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "A JSON object is required"}), 400
    username = data.get('username')
    email = data.get('email')
    password = data.get('password')
    user_type = data.get('userType', 'student')  # Default to student

    if user_type not in {'student', 'teacher'}:
        return jsonify({"success": False, "error": "Invalid account type"}), 400
    if user_type == 'teacher' and os.getenv('ALLOW_TEACHER_SIGNUP', 'false').lower() != 'true':
        return jsonify({
            "success": False,
            "error": "Teacher account creation is disabled. Contact an administrator.",
        }), 403

    if not all(
        isinstance(value, str) and value.strip()
        for value in (username, email, password)
    ):
        return jsonify({"success": False, "error": "All fields required"}), 400

    db = current_app.config.get("DB")
    
    # Choose collection based on user type
    if user_type == 'teacher':
        auth_col = db.auth_teachers
        employee_id = data.get('employeeId')
        department = data.get('department')
        if employee_id is not None and not isinstance(employee_id, str):
            return jsonify({"success": False, "error": "Employee ID must be a string"}), 400
    else:
        auth_col = db.auth_users
    
    # Check if email already exists in the appropriate collection
    if auth_col.find_one({'email': email}):
        return jsonify({
            "success": False, 
            "error": f"Email already registered as {user_type}"
        }), 400

    hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')

    # Prepare user document
    user_doc = {
        "username": username,
        "email": email,
        "password": hashed_pw,
        "userType": user_type,
        "status": "active",
        "created_at": time.time()
    }
    
    # Add type-specific fields
    if user_type == 'teacher':
        user_doc["role"] = "teacher"
        if isinstance(employee_id, str) and employee_id.strip():
            user_doc["employeeId"] = employee_id.strip()
        if isinstance(department, str) and department.strip():
            user_doc["department"] = department.strip()
    
    auth_col.insert_one(user_doc)

    return jsonify({
        "success": True, 
        "message": f"{user_type.capitalize()} registered successfully"
    })

@auth_bp.route('/api/signin', methods=['POST'])
def api_signin():
    data = request.get_json(silent=True) or {}
    email = data.get('email')
    password = data.get('password')
    user_type = data.get('userType', 'student')  # Default to student

    if not all([email, password]):
        return jsonify({"success": False, "error": "Email and password required"}), 400
    if not current_app.config.get("SECRET_KEY"):
        return jsonify({"success": False, "error": "Server authentication is not configured"}), 503

    db = current_app.config.get("DB")
    
    # Choose collection based on user type
    if user_type == 'teacher':
        auth_col = db.auth_teachers
        user_role = "teacher"
    else:
        auth_col = db.auth_users
        user_role = "student"
    
    # Find user in appropriate collection
    try:
        user = auth_col.find_one({'email': email})
    except PyMongoError as exc:
        current_app.logger.error("Database unavailable during signin: %s", exc)
        return jsonify({
            "success": False,
            "error": "Database unavailable. Please check MongoDB Atlas connectivity."
        }), 503
    
    if not user:
        return jsonify({
            "success": False, 
            "error": f"No {user_type} account found with this email"
        }), 401
    
    # Check password
    if not bcrypt.check_password_hash(user['password'], password):
        return jsonify({
            "success": False, 
            "error": "Invalid password"
        }), 401
    
    # Check if account is active
    if user.get('status') == 'inactive':
        return jsonify({
            "success": False, 
            "error": "Account is deactivated. Contact administrator."
        }), 401

    session.clear()
    session["user_id"] = str(user['_id'])
    session["user_email"] = user['email']
    session["user_type"] = user_role

    # Prepare response based on user type
    user_info = {
        "_id": str(user['_id']),
        "username": user['username'],
        "email": user['email'],
        "userType": user_type,
        "role": user_role
    }
    
    # Add type-specific information
    if user_type == 'teacher':
        user_info.update({
            "employeeId": user.get('employeeId'),
            "department": user.get('department'),
            "name": user['username']  # Use username as display name for teachers
        })
        
        # Check if teacher has student record too (optional)
        student_record = db.students.find_one({'email': email})
        if student_record:
            user_info['hasStudentRecord'] = True
            user_info['studentId'] = student_record.get('studentId')
    else:
        # For students, try to get student record
        student_record = db.students.find_one({'email': email})
        if student_record:
            user_info.update({
                "studentId": student_record.get('studentId'),
                "studentName": student_record.get('studentName'),
                "department": student_record.get('department'),
                "hasStudentRecord": True
            })

    return jsonify({
        "success": True, 
        "message": f"Signed in successfully as {user_type}",
        "user": user_info,
        "userType": user_type
    })

@auth_bp.route('/api/logout', methods=['POST'])
def api_logout():
    session.clear()
    return jsonify({"success": True, "message": "Logged out successfully"})

# Additional route to check user type and permissions
@auth_bp.route('/api/user/profile', methods=['GET'])
def get_user_profile():
    """Get current user's profile information"""
    user_email = session.get("user_email")
    user_type = session.get("user_type")
    if not user_email:
        return jsonify({"success": False, "error": "Authentication required"}), 401
    
    db = current_app.config.get("DB")
    
    # Get user from appropriate collection
    if user_type == 'teacher':
        auth_col = db.auth_teachers
    else:
        auth_col = db.auth_users
    
    user = auth_col.find_one({'email': user_email}, {'password': 0})  # Exclude password
    
    if not user:
        return jsonify({"success": False, "error": "User not found"}), 404
    
    user['_id'] = str(user['_id'])
    
    return jsonify({
        "success": True,
        "user": user
    })

# Route to switch user type (if user has both teacher and student accounts)
@auth_bp.route('/api/switch-role', methods=['POST'])
def switch_user_role():
    """Allow users to switch between teacher and student roles if they have both"""
    if not session.get("user_id"):
        return jsonify({"success": False, "error": "Authentication required"}), 401
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "A JSON object is required"}), 400
    user_email = session.get("user_email")
    target_type = data.get('targetType')  # 'teacher' or 'student'
    
    if not user_email or target_type not in {"teacher", "student"}:
        return jsonify({"success": False, "error": "Valid target type required"}), 400
    
    db = current_app.config.get("DB")
    
    # Check if user exists in target collection
    if target_type == 'teacher':
        target_col = db.auth_teachers
    else:
        target_col = db.auth_users
    
    target_user = target_col.find_one({'email': user_email})
    
    if not target_user:
        return jsonify({
            "success": False, 
            "error": f"No {target_type} account found for this email"
        }), 404

    session["user_id"] = str(target_user["_id"])
    session["user_type"] = target_type
    
    # Return user info for the target role
    user_info = {
        "_id": str(target_user['_id']),
        "username": target_user['username'],
        "email": target_user['email'],
        "userType": target_type
    }
    
    if target_type == 'teacher':
        user_info.update({
            "employeeId": target_user.get('employeeId'),
            "department": target_user.get('department')
        })
    
    return jsonify({
        "success": True,
        "message": f"Switched to {target_type} role",
        "user": user_info,
        "userType": target_type
    })
