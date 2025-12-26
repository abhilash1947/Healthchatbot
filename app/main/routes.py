from flask import render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from flask_mail import Message
from . import main
from .. import db, mail
from ..models import InteractionHistory, User, Feedback
from ..decorators import owner_required
from sqlalchemy import func
from datetime import datetime

@main.route('/')
def index():
    if current_user.is_authenticated:
        return render_template('index.html')
    return redirect(url_for('auth.login'))

@main.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        current_password = request.form.get('current_password')
        new_password = request.form.get('new_password')

        if not current_password or not new_password:
            flash('Both current and new passwords are required.', 'error')
            return redirect(url_for('main.profile'))

        if not current_user.check_password(current_password):
            flash('Invalid current password.', 'error')
            return redirect(url_for('main.profile'))
        
        current_user.set_password(new_password)
        db.session.commit()
        flash('Password updated successfully.', 'success')
        return redirect(url_for('main.profile'))

    page = request.args.get('page', 1, type=int)
    interactions = InteractionHistory.query.filter_by(user_id=current_user.id)\
        .order_by(InteractionHistory.timestamp.desc())\
        .paginate(page=page, per_page=10, error_out=False)
        
    return render_template('profile.html', interactions=interactions)

@main.route('/interaction/delete/<int:id>', methods=['POST'])
@login_required
def delete_interaction(id):
    interaction = InteractionHistory.query.get_or_404(id)
    if interaction.user_id != current_user.id:
        flash('You do not have permission to delete this record.', 'error')
        return redirect(url_for('main.profile'))
    
    db.session.delete(interaction)
    db.session.commit()
    flash('Chat record deleted.', 'success')
    return redirect(url_for('main.profile'))

@main.route('/admin')
@login_required
@owner_required
def admin():
    interactions = InteractionHistory.query.all()
    return render_template('admin.html', interactions=interactions)

@main.route('/dashboard')
@login_required
@owner_required
def dashboard():
    total_users = User.query.count()
    total_interactions = InteractionHistory.query.count()
    
    feedback_summary = db.session.query(Feedback.rating, func.count(Feedback.rating)).group_by(Feedback.rating).all()
    
    good_feedback = dict(feedback_summary).get('good', 0)
    bad_feedback = dict(feedback_summary).get('bad', 0)

    frequent_questions = db.session.query(InteractionHistory.user_input, func.count(InteractionHistory.user_input).label('count')).group_by(InteractionHistory.user_input).order_by(func.count(InteractionHistory.user_input).desc()).limit(10).all()

    return render_template('dashboard.html',
                           total_users=total_users,
                           total_interactions=total_interactions,
                           good_feedback=good_feedback,
                           bad_feedback=bad_feedback,
                           frequent_questions=frequent_questions)


@main.route('/about')
def about():
    return render_template('about.html')

@main.route('/helpline')
def helpline():
    return render_template('helpline.html')

@main.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        subject = request.form.get('subject')
        message_body = request.form.get('message')

        if not all([name, email, subject, message_body]):
            flash('Please fill in all fields.', 'error')
            return redirect(url_for('main.contact'))

        # Check if mail is configured
        if not current_app.config.get('MAIL_USERNAME'):
            flash('Email service is not configured. Please contact admin.', 'error')
            return redirect(url_for('main.contact'))

        try:
            html_body = render_template(
                'email/contact_form.html',
                sender_name=name,
                sender_email=email,
                email_subject=subject,
                message_body=message_body,
                now=datetime.utcnow()
            )

            msg = Message(
                subject=f"New Contact Form: {subject}",
                recipients=[current_app.config['MAIL_USERNAME']], # Send to admin
                body=f"Name: {name}\nEmail: {email}\n\nMessage:\n{message_body}", # Plain text fallback
                html=html_body,
                reply_to=email
            )
            mail.send(msg)
            flash('Your message has been sent successfully!', 'success')
        except Exception as e:
            flash(f'An error occurred while sending email: {str(e)}', 'error')

        return redirect(url_for('main.contact'))

    return render_template('contact.html')
