from flask import Flask, render_template, redirect, url_for, flash, request
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, TextAreaField, SelectField
from wtforms.validators import DataRequired, Length, EqualTo, Email
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import LoginManager, UserMixin, login_user, logout_user, current_user
from datetime import datetime
import os
import sqlite3

app = Flask(__name__)
app.config['SECRET_KEY'] = 'ваш-секретный-ключ'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'


# Модель пользователя
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(20), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), default='user', nullable=False)
    tickets = db.relationship('Ticket', backref='author', lazy=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


# Модель заявки
class Ticket(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='Новая', nullable=False)
    date_created = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)


# Форма регистрации
class RegistrationForm(FlaskForm):
    username = StringField('Имя пользователя', validators=[DataRequired(), Length(min=2, max=20)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Пароль', validators=[DataRequired()])
    confirm_password = PasswordField('Подтвердите пароль', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('Зарегистрироваться')


# Форма входа
class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Пароль', validators=[DataRequired()])
    submit = SubmitField('Войти')


# Форма создания заявки
class TicketForm(FlaskForm):
    title = StringField('Тема заявки', validators=[DataRequired(), Length(max=100)])
    description = TextAreaField('Объяснение проблемы', validators=[DataRequired()])
    submit = SubmitField('Создать заявку')


# Форма ответа на заявку
class ReplyForm(FlaskForm):
    reply = TextAreaField('Ответ', validators=[DataRequired()])
    status = SelectField('Статус', choices=[
        ('Новая', 'Новая'),
        ('В работе', 'В работе'),
        ('Решена', 'Решена'),
        ('Закрыта', 'Закрыта')
    ])
    submit = SubmitField('Ответить')


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


def init_db():
    """Инициализация базы данных с созданием тестовых данных"""
    with app.app_context():
        # Удаляем все таблицы и создаем заново
        db.drop_all()
        db.create_all()

        # Создаем тестового администратора
        admin_user = User(
            username='admin',
            email='admin@example.com',
            role='admin'
        )
        admin_user.set_password('admin123')
        db.session.add(admin_user)

        # Создаем тестового пользователя
        test_user = User(
            username='testuser',
            email='user@example.com',
            role='user'
        )
        test_user.set_password('user123')
        db.session.add(test_user)

        # Создаем тестовые заявки
        ticket1 = Ticket(
            title='Проблема с входом в систему',
            description='Не могу войти в систему, выдает ошибку аутентификации',
            user_id=2,  # ID testuser
            status='Новая'
        )
        db.session.add(ticket1)

        ticket2 = Ticket(
            title='Не работает кнопка отправки',
            description='Кнопка "Отправить" на форме не реагирует на клики',
            user_id=2,
            status='В работе'
        )
        db.session.add(ticket2)

        db.session.commit()
        print("База данных инициализирована с тестовыми данными!")


@app.route('/')
def home():
    return render_template('home.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    form = RegistrationForm()
    if form.validate_on_submit():
        # Проверяем, есть ли уже пользователь с таким email или username
        existing_user = User.query.filter(
            (User.email == form.email.data) | (User.username == form.username.data)).first()
        if existing_user:
            flash('Пользователь с таким email или именем уже существует', 'danger')
            return render_template('register.html', form=form)

        hashed_password = generate_password_hash(form.password.data)
        user = User(
            username=form.username.data,
            email=form.email.data,
            password_hash=hashed_password,
            role='user'  # По умолчанию все новые пользователи - обычные пользователи
        )
        db.session.add(user)
        db.session.commit()
        flash('Аккаунт создан! Теперь вы можете войти.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and user.check_password(form.password.data):
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('dashboard'))
        else:
            flash('Неверный email или пароль', 'danger')
    return render_template('login.html', form=form)


@app.route('/dashboard')
def dashboard():
    if current_user.is_authenticated:
        tickets = Ticket.query.filter_by(user_id=current_user.id).order_by(Ticket.date_created.desc()).all()
        username = current_user.username
    else:
        tickets = []
        username = "Гость"

    return render_template('dashboard.html', username=username, tickets=tickets)


@app.route('/create_ticket', methods=['GET', 'POST'])
def create_ticket():
    form = TicketForm()
    if form.validate_on_submit():
        ticket = Ticket(title=form.title.data, description=form.description.data, user_id=current_user.id)
        db.session.add(ticket)
        db.session.commit()
        flash('Заявка успешно создана!', 'success')
        return redirect(url_for('dashboard'))
    return render_template('create_ticket.html', form=form)


@app.route('/ticket/<int:ticket_id>')
def view_ticket(ticket_id):
    ticket = Ticket.query.get_or_404(ticket_id)
    if current_user.is_authenticated and ticket.user_id != current_user.id and current_user.role != 'admin':
        flash('У вас нет доступа к этой заявке', 'danger')
        return redirect(url_for('dashboard'))
    return render_template('view_ticket.html', ticket=ticket)


# Страница 1: Список всех заявок
@app.route('/all_tickets')
def all_tickets():
    try:
        tickets = Ticket.query.order_by(Ticket.date_created.desc()).all()
        return render_template('all_tickets.html', tickets=tickets)
    except Exception as e:
        flash('Ошибка при загрузке заявок. Попробуйте обновить страницу.', 'danger')
        return redirect(url_for('home'))


# Страница ответа на заявку
@app.route('/ticket/<int:ticket_id>/reply', methods=['GET', 'POST'])
def reply_ticket(ticket_id):
    if not current_user.is_authenticated:
        flash('Для ответа на заявку необходимо войти в систему', 'warning')
        return redirect(url_for('login'))

    ticket = Ticket.query.get_or_404(ticket_id)
    form = ReplyForm()

    if form.validate_on_submit():
        ticket.status = form.status.data
        db.session.commit()
        flash('Ответ отправлен и статус обновлен!', 'success')
        return redirect(url_for('all_tickets'))

    return render_template('reply_ticket.html', ticket=ticket, form=form)


# Страница 2: Список всех пользователей
@app.route('/all_users')
def all_users():
    try:
        users = User.query.order_by(User.created_at.desc()).all()
        return render_template('all_users.html', users=users)
    except Exception as e:
        flash('Ошибка при загрузке пользователей. Попробуйте обновить страницу.', 'danger')
        return redirect(url_for('home'))


# Страница 3: Панель администратора
@app.route('/admin')
def admin_panel():
    try:
        total_users = User.query.count()
        total_tickets = Ticket.query.count()
        new_tickets = Ticket.query.filter_by(status='Новая').count()

        return render_template('admin_panel.html',
                               total_users=total_users,
                               total_tickets=total_tickets,
                               new_tickets=new_tickets)
    except Exception as e:
        flash('Ошибка при загрузке панели администратора. Попробуйте обновить страницу.', 'danger')
        return redirect(url_for('home'))


@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('home'))


@app.route('/init-db')
def init_database():
    """Маршрут для принудительной инициализации базы данных"""
    init_db()
    flash('База данных успешно инициализирована!', 'success')
    return redirect(url_for('home'))


if __name__ == '__main__':
    # Проверяем, существует ли база данных и корректна ли ее структура
    try:
        with app.app_context():
            # Пробуем выполнить простой запрос к базе данных
            User.query.first()
    except Exception as e:
        print("Обнаружена проблема с базой данных. Инициализируем заново...")
        init_db()

    app.run(debug=True)