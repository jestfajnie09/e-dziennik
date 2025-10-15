from flask import Flask, render_template, redirect, url_for, flash, request, jsonify, g
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date
from functools import wraps

# --- KONFIGURACJA APLIKACJI ---
app = Flask(__name__)
app.config['SECRET_KEY'] = 'bardzo_sekretny_klucz_dla_e_dziennika_v1'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///edziennik.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'logowanie'
login_manager.login_message = 'Zaloguj się, aby uzyskać dostęp do tej strony.'
login_manager.login_message_category = 'warning'

# --- KONTEKST GLOBALNY JINJA2 ---
@app.context_processor
def inject_global_vars():
    """Udostępnia 'date', 'datetime' i 'now()' wszystkim szablonom Jinja2."""
    return dict(date=date, datetime=datetime, now=datetime.now)

# --- FUNKCJE I DEKORATORY POMOCNICZE ---

@login_manager.user_loader
def load_user(user_id):
    return Uzytkownik.query.get(int(user_id))

def role_required(role):
    """Dekorator ograniczający dostęp tylko do określonej roli, z uwzględnieniem Admina."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('logowanie', next=request.url))
            
            # Admin ma dostęp do wszystkich sekcji (admin ORAZ nauczyciel)
            has_access = (current_user.rola == role) or (current_user.rola == 'admin')
            
            if not has_access:
                flash('Brak uprawnień dostępu do tej sekcji.', 'danger')
                return redirect(url_for('glowna'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

@app.before_request
def before_request():
    g.user = current_user

# --- MODELE BAZY DANYCH ---

# Relacja wiele do wielu: Przedmiot <-> Klasa
klasa_przedmiot = db.Table('klasa_przedmiot',
    db.Column('klasa_id', db.Integer, db.ForeignKey('klasy.id'), primary_key=True),
    db.Column('przedmiot_id', db.Integer, db.ForeignKey('przedmioty.id'), primary_key=True)
)

class Uzytkownik(UserMixin, db.Model):
    __tablename__ = 'uzytkownicy'
    id = db.Column(db.Integer, primary_key=True)
    login = db.Column(db.String(80), unique=True, nullable=False)
    haslo_hash = db.Column(db.String(256), nullable=False)
    imie = db.Column(db.String(50), nullable=False)
    nazwisko = db.Column(db.String(50), nullable=False)
    rola = db.Column(db.String(20), nullable=False) 
    
    # Uczeń należy do jednej klasy (klasa_uczniow)
    klasa_id = db.Column(db.Integer, db.ForeignKey('klasy.id', ondelete='SET NULL'), nullable=True) 
    klasa_uczniow = db.relationship('Klasa', backref=db.backref('uczniowie', cascade='all, delete-orphan'), foreign_keys=[klasa_id])
    
    oceny = db.relationship('Ocena', backref='uczen_ocena', lazy=True, foreign_keys='Ocena.uczen_id', cascade='all, delete-orphan')
    frekwencja = db.relationship('Frekwencja', backref='uczen_frekwencja', lazy=True, foreign_keys='Frekwencja.uczen_id', cascade='all, delete-orphan')
    uwagi = db.relationship('Uwaga', backref='uczen_uwaga', lazy=True, foreign_keys='Uwaga.uczen_id', cascade='all, delete-orphan')
    
    # Przedmioty nauczane przez tego użytkownika (Nauczyciel/Admin)
    przedmioty_nauczane = db.relationship('Przedmiot', backref='nauczyciel', lazy='dynamic', foreign_keys='Przedmiot.nauczyciel_id')
    zadania_wystawione = db.relationship('ZadanieDomowe', backref='nauczyciel_zadania', lazy=True, foreign_keys='ZadanieDomowe.nauczyciel_id', cascade='all, delete-orphan')
    
    def set_password(self, password):
        self.haslo_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.haslo_hash, password)

    def get_full_name(self):
        return f"{self.imie} {self.nazwisko}"
        
    def to_dict(self):
        return {
            'id': self.id,
            'imie': self.imie,
            'nazwisko': self.nazwisko,
            'login': self.login,
            'klasa_id': self.klasa_id,
            'full_name': self.get_full_name(),
            'rola': self.rola
        }

class Klasa(db.Model):
    __tablename__ = 'klasy'
    id = db.Column(db.Integer, primary_key=True)
    nazwa = db.Column(db.String(20), unique=True, nullable=False)
    # Wychowawca klasy
    wychowawca_id = db.Column(db.Integer, db.ForeignKey('uzytkownicy.id', ondelete='SET NULL'), nullable=True) 
    wychowawca = db.relationship('Uzytkownik', backref='klasa_wychowawcza', foreign_keys=[wychowawca_id])
    
    # Relacja wiele-do-wielu z Przedmiot
    przedmioty = db.relationship('Przedmiot', secondary=klasa_przedmiot, lazy='subquery',
                                 backref=db.backref('klasy_przedmiotu', lazy=True))

class Przedmiot(db.Model):
    __tablename__ = 'przedmioty'
    id = db.Column(db.Integer, primary_key=True)
    nazwa = db.Column(db.String(100), unique=True, nullable=False)
    # Nauczyciel uczący tego przedmiotu
    nauczyciel_id = db.Column(db.Integer, db.ForeignKey('uzytkownicy.id', ondelete='SET NULL'), nullable=True) 
    
    oceny = db.relationship('Ocena', backref='przedmiot_ocena', lazy=True, cascade='all, delete-orphan')

class Ocena(db.Model):
    __tablename__ = 'oceny'
    id = db.Column(db.Integer, primary_key=True)
    uczen_id = db.Column(db.Integer, db.ForeignKey('uzytkownicy.id'), nullable=False)
    przedmiot_id = db.Column(db.Integer, db.ForeignKey('przedmioty.id'), nullable=False)
    wartosc = db.Column(db.String(5), nullable=False) 
    kategoria = db.Column(db.String(50), nullable=True) 
    data_wystawienia = db.Column(db.Date, default=date.today, nullable=False)
    nauczyciel_id = db.Column(db.Integer, db.ForeignKey('uzytkownicy.id'), nullable=False)
    nauczyciel_oceniajacy = db.relationship('Uzytkownik', backref='oceny_wystawione', foreign_keys=[nauczyciel_id])

class Frekwencja(db.Model):
    __tablename__ = 'frekwencja'
    id = db.Column(db.Integer, primary_key=True)
    uczen_id = db.Column(db.Integer, db.ForeignKey('uzytkownicy.id'), nullable=False)
    przedmiot = db.Column(db.String(100), nullable=False)
    data = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(50), nullable=False) 
    nauczyciel_id = db.Column(db.Integer, db.ForeignKey('uzytkownicy.id'), nullable=False)

class Uwaga(db.Model):
    __tablename__ = 'uwagi'
    id = db.Column(db.Integer, primary_key=True)
    uczen_id = db.Column(db.Integer, db.ForeignKey('uzytkownicy.id'), nullable=False)
    data = db.Column(db.DateTime, default=datetime.now, nullable=False)
    tresc = db.Column(db.Text, nullable=False)
    typ = db.Column(db.String(20), nullable=False)
    nauczyciel_id = db.Column(db.Integer, db.ForeignKey('uzytkownicy.id'), nullable=False)

class Termin(db.Model):
    __tablename__ = 'terminarz'
    id = db.Column(db.Integer, primary_key=True)
    tytul = db.Column(db.String(150), nullable=False)
    data = db.Column(db.Date, nullable=False)
    klasa_id = db.Column(db.Integer, db.ForeignKey('klasy.id'), nullable=True) 
    autor_id = db.Column(db.Integer, db.ForeignKey('uzytkownicy.id'), nullable=False)

class ZadanieDomowe(db.Model):
    __tablename__ = 'zadania_domowe'
    id = db.Column(db.Integer, primary_key=True)
    klasa_id = db.Column(db.Integer, db.ForeignKey('klasy.id'), nullable=False)
    data_oddania = db.Column(db.Date, nullable=False)
    przedmiot = db.Column(db.String(100), nullable=False) 
    tresc = db.Column(db.Text, nullable=False)
    nauczyciel_id = db.Column(db.Integer, db.ForeignKey('uzytkownicy.id'), nullable=False) 
    klasa = db.relationship('Klasa', backref='zadania', lazy=True, foreign_keys=[klasa_id])

class Ogloszenie(db.Model):
    __tablename__ = 'ogloszenia'
    id = db.Column(db.Integer, primary_key=True)
    tytul = db.Column(db.String(200), nullable=False)
    tresc = db.Column(db.Text, nullable=False)
    data = db.Column(db.DateTime, default=datetime.now, nullable=False) 
    autor_id = db.Column(db.Integer, db.ForeignKey('uzytkownicy.id'), nullable=False)

# --- WIDOKI (ROUTES) ---

@app.route('/')
@login_required
def glowna():
    if current_user.rola == 'uczen':
        return redirect(url_for('uczen_oceny'))
    return render_template('glowna.html', user=current_user)

@app.route('/login', methods=['GET', 'POST'])
def logowanie():
    if current_user.is_authenticated:
        return redirect(url_for('glowna'))
    
    if request.method == 'POST':
        login = request.form.get('login')
        haslo = request.form.get('haslo')
        user = Uzytkownik.query.filter_by(login=login).first()

        if user and user.check_password(haslo):
            login_user(user)
            flash(f'Witaj, {user.imie}!', 'success')
            next_page = request.args.get('next')
            return redirect(next_page or url_for('glowna'))
        else:
            flash('Nieprawidłowy login lub hasło.', 'danger')
            
    return render_template('logowanie.html')

@app.route('/logout')
@login_required
def wylogowanie():
    logout_user()
    flash('Zostałeś wylogowany.', 'info')
    return redirect(url_for('logowanie'))

# --- WIDOKI UCZNIA ---

@app.route('/uczen/oceny')
@login_required
@role_required('uczen')
def uczen_oceny():
    oceny = Ocena.query.filter_by(uczen_id=current_user.id).all()
    return render_template('uczen_oceny.html', user=current_user, oceny=oceny)

@app.route('/uczen/frekwencja')
@login_required
@role_required('uczen')
def uczen_frekwencja():
    frekwencja_ucznia = Frekwencja.query.filter_by(uczen_id=current_user.id).order_by(Frekwencja.data.desc()).all()
    return render_template('uczen_frekwencja.html', user=current_user, frekwencja_ucznia=frekwencja_ucznia)

@app.route('/uczen/uwagi')
@login_required
@role_required('uczen')
def uczen_uwagi():
    uwagi_ucznia = Uwaga.query.filter_by(uczen_id=current_user.id).order_by(Uwaga.data.desc()).all()
    return render_template('uczen_uwagi.html', user=current_user, uwagi_ucznia=uwagi_ucznia)
    
@app.route('/uczen/zadania')
@login_required
@role_required('uczen')
def uczen_zadania():
    if not current_user.klasa_id:
        flash('Nie jesteś przypisany do żadnej klasy.', 'warning')
        return redirect(url_for('glowna'))
    zadania = ZadanieDomowe.query.filter_by(klasa_id=current_user.klasa_id).order_by(ZadanieDomowe.data_oddania.asc()).all()
    return render_template('uczen_zadania.html', user=current_user, zadania=zadania)

# --- WIDOKI NAUCZYCIEL/ADMIN ---

@app.route('/nauczyciel/dashboard')
@login_required
@role_required('nauczyciel')
def nauczyciel_dashboard():
    return render_template('glowna.html', user=current_user)

@app.route('/nauczyciel/oceny/wybierz')
@login_required
@role_required('nauczyciel')
def nauczyciel_wybierz_klase_przedmiot():
    przedmioty_n = current_user.przedmioty_nauczane.all() 
    return render_template('nauczyciel_wybierz_klase_przedmiot.html', user=current_user, przedmioty=przedmioty_n)

@app.route('/nauczyciel/oceny/dodaj', methods=['GET', 'POST'])
@login_required
@role_required('nauczyciel')
def nauczyciel_dodaj_ocene():
    klasy = Klasa.query.all()
    przedmioty = current_user.przedmioty_nauczane.all()
    
    if request.method == 'POST':
        uczen_id = request.form.get('uczen_id')
        przedmiot_id = request.form.get('przedmiot_id')
        wartosc = request.form.get('wartosc')
        kategoria = request.form.get('kategoria')
        
        if not all([uczen_id, przedmiot_id, wartosc]):
            flash('Błąd: Wypełnij wszystkie wymagane pola.', 'danger')
            return redirect(url_for('nauczyciel_dodaj_ocene'))

        nowa_ocena = Ocena(
            uczen_id=int(uczen_id), 
            przedmiot_id=int(przedmiot_id), 
            wartosc=wartosc, 
            kategoria=kategoria,
            nauczyciel_id=current_user.id
        )
        try:
            db.session.add(nowa_ocena)
            db.session.commit()
            flash('Ocena została pomyślnie dodana.', 'success')
            return redirect(url_for('nauczyciel_dodaj_ocene'))
        except Exception as e:
            db.session.rollback()
            flash(f'Błąd dodawania oceny: {e}', 'danger')

    return render_template('nauczyciel_dodaj_ocene.html', user=current_user, klasy=klasy, przedmioty=przedmioty)

@app.route('/nauczyciel/frekwencja/dodaj', methods=['GET', 'POST'])
@login_required
@role_required('nauczyciel')
def nauczyciel_dodaj_frekwencje():
    klasy_do_wyboru = Klasa.query.all()
    
    if current_user.rola == 'nauczyciel':
         przedmioty_do_formularza = current_user.przedmioty_nauczane.all()
    else: 
         przedmioty_do_formularza = Przedmiot.query.all()
    
    if request.method == 'POST':
        klasa_id = request.form.get('klasa_id')
        przedmiot = request.form.get('przedmiot')
        data_str = request.form.get('data')
        
        try:
            data = datetime.strptime(data_str, '%Y-%m-%d').date()
        except (ValueError, TypeError):
            flash('Błędny format daty.', 'danger')
            return render_template('nauczyciel_dodaj_frekwencje.html', user=current_user, klasy_do_wyboru=klasy_do_wyboru, przedmioty_do_formularza=przedmioty_do_formularza)
        
        if current_user.rola == 'nauczyciel' and not any(p.nazwa == przedmiot for p in current_user.przedmioty_nauczane.all()):
            flash('Nie masz uprawnień do dodawania frekwencji dla tego przedmiotu.', 'danger')
            return redirect(url_for('nauczyciel_dodaj_frekwencje'))
            
        uczniowie_klasy = Uzytkownik.query.filter_by(klasa_id=klasa_id, rola='uczen').all()
        
        if not uczniowie_klasy:
             flash('Brak uczniów w wybranej klasie.', 'warning')
             return render_template('nauczyciel_dodaj_frekwencje.html', user=current_user, klasy_do_wyboru=klasy_do_wyboru, przedmioty_do_formularza=przedmioty_do_formularza)
        
        try:
            for uczen in uczniowie_klasy:
                status = request.form.get(f'status_{uczen.id}')
                if status:
                    istniejacy_wpis = Frekwencja.query.filter_by(
                        uczen_id=uczen.id, 
                        przedmiot=przedmiot, 
                        data=data
                    ).first()
                    
                    if istniejacy_wpis:
                        istniejacy_wpis.status = status
                    else:
                        nowy_wpis = Frekwencja(
                            uczen_id=uczen.id, 
                            przedmiot=przedmiot, 
                            data=data, 
                            status=status,
                            nauczyciel_id=current_user.id
                        )
                        db.session.add(nowy_wpis)

            db.session.commit()
            flash(f'Frekwencja dla klasy {Klasa.query.get(klasa_id).nazwa} została zapisana.', 'success')
            return redirect(url_for('nauczyciel_dodaj_frekwencje'))
        except Exception as e:
            db.session.rollback()
            flash(f'Błąd dodawania frekwencji: {e}', 'danger')
            
    return render_template('nauczyciel_dodaj_frekwencje.html', 
                           user=current_user, 
                           klasy_do_wyboru=klasy_do_wyboru,
                           przedmioty_do_formularza=przedmioty_do_formularza
                           )

@app.route('/nauczyciel/uwagi/dodaj', methods=['GET', 'POST'])
@login_required
@role_required('nauczyciel')
def nauczyciel_dodaj_uwage():
    uczniowie_do_wyboru = Uzytkownik.query.filter_by(rola='uczen').order_by(Uzytkownik.nazwisko).all()
    if request.method == 'POST':
        uczen_id = request.form.get('uczen_id')
        typ = request.form.get('typ')
        tresc = request.form.get('tresc')
        
        nowa_uwaga = Uwaga(
            uczen_id=int(uczen_id), 
            typ=typ, 
            tresc=tresc,
            nauczyciel_id=current_user.id
        )
        
        try:
            db.session.add(nowa_uwaga)
            db.session.commit()
            flash('Uwaga została pomyślnie dodana.', 'success')
            return redirect(url_for('nauczyciel_dodaj_uwage'))
        except Exception as e:
            db.session.rollback()
            flash(f'Błąd dodawania uwagi: {e}', 'danger')

    return render_template('nauczyciel_dodaj_uwagi.html', user=current_user, uczniowie_do_wyboru=uczniowie_do_wyboru)

@app.route('/nauczyciel/zadania/dodaj', methods=['GET', 'POST'])
@login_required
@role_required('nauczyciel')
def nauczyciel_dodaj_zadanie():
    user = g.user
    przedmioty = user.przedmioty_nauczane.all()
    
    dostepne_klasy = set()
    for przedmiot in przedmioty:
        dostepne_klasy.update(przedmiot.klasy_przedmiotu) 
        
    sorted_klasy = sorted(list(dostepne_klasy), key=lambda k: k.nazwa)
            
    if request.method == 'POST':
        klasa_id = request.form.get('klasa_id')
        data_oddania = datetime.strptime(request.form.get('data_oddania'), '%Y-%m-%d').date()
        przedmiot_nazwa = request.form.get('przedmiot')
        tresc = request.form.get('tresc')
        
        zadanie = ZadanieDomowe(
            klasa_id=klasa_id, 
            data_oddania=data_oddania, 
            przedmiot=przedmiot_nazwa, 
            tresc=tresc, 
            nauczyciel_id=current_user.id
        )
        try:
            db.session.add(zadanie)
            db.session.commit()
            flash('Zadanie domowe zostało dodane.', 'success')
            return redirect(url_for('nauczyciel_lista_zadan'))
        except Exception as e:
            db.session.rollback()
            flash(f'Błąd dodawania zadania: {e}', 'danger')
            
    return render_template('nauczyciel_dodaj_zadanie.html', 
                           user=user, 
                           klasy=sorted_klasy, 
                           przedmioty=przedmioty)

@app.route('/nauczyciel/zadania/lista', methods=['GET'])
@login_required
@role_required('nauczyciel')
def nauczyciel_lista_zadan():
    zadania = ZadanieDomowe.query.filter_by(nauczyciel_id=current_user.id).order_by(ZadanieDomowe.data_oddania.desc()).all()
    return render_template('nauczyciel_lista_zadan.html', user=current_user, zadania=zadania)

@app.route('/ogloszenia')
@login_required
def ogloszenia_lista():
    ogloszenia = Ogloszenie.query.order_by(Ogloszenie.data.desc()).all()
    return render_template('ogloszenia_lista.html', user=current_user, ogloszenia=ogloszenia)

@app.route('/ogloszenia/zarzadzaj')
@login_required
@role_required('nauczyciel')
def ogloszenia_zarzadzaj_lista():
    if current_user.rola == 'admin':
        ogloszenia = Ogloszenie.query.order_by(Ogloszenie.data.desc()).all()
    else:
        ogloszenia = Ogloszenie.query.filter_by(autor_id=current_user.id).order_by(Ogloszenie.data.desc()).all()
        
    return render_template('ogloszenia_zarzadzaj_lista.html', user=current_user, ogloszenia=ogloszenia)

@app.route('/ogloszenia/dodaj', methods=['GET', 'POST'])
@login_required
@role_required('nauczyciel')
def ogloszenia_dodaj():
    if request.method == 'POST':
        tytul = request.form.get('tytul')
        tresc = request.form.get('tresc')
        
        ogloszenie = Ogloszenie(tytul=tytul, tresc=tresc, autor_id=current_user.id)
        
        try:
            db.session.add(ogloszenie)
            db.session.commit()
            flash('Ogłoszenie zostało pomyślnie dodane.', 'success')
            return redirect(url_for('ogloszenia_zarzadzaj_lista'))
        except Exception as e:
            db.session.rollback()
            flash(f'Błąd dodawania ogłoszenia: {e}', 'danger')
            
    return render_template('ogloszenia_dodaj.html', user=current_user)

@app.route('/ogloszenia/usun/<int:ogloszenie_id>', methods=['POST'])
@login_required
@role_required('nauczyciel')
def ogloszenia_usun(ogloszenie_id):
    ogloszenie = Ogloszenie.query.get_or_404(ogloszenie_id)
    if ogloszenie.autor_id != current_user.id and current_user.rola != 'admin':
        flash('Nie masz uprawnień do usunięcia tego ogłoszenia.', 'danger')
        return redirect(url_for('ogloszenia_zarzadzaj_lista'))
        
    try:
        db.session.delete(ogloszenie)
        db.session.commit()
        flash('Ogłoszenie usunięte pomyślnie.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Błąd podczas usuwania ogłoszenia: {e}', 'danger')
    
    return redirect(url_for('ogloszenia_zarzadzaj_lista'))


@app.route('/terminarz')
@login_required
def terminarz():
    klasa_id = current_user.klasa_id if current_user.rola == 'uczen' else None
    
    query = Termin.query.order_by(Termin.data.asc())
    
    if current_user.rola == 'uczen' and klasa_id:
         # Uczeń widzi terminy tylko dla swojej klasy lub ogólne (klasa_id=None)
        query = Termin.query.filter((Termin.klasa_id == klasa_id) | (Termin.klasa_id.is_(None))).order_by(Termin.data.asc())

    terminy = query.all()
    return render_template('terminarz.html', user=current_user, terminy=terminy)

@app.route('/terminarz/dodaj', methods=['GET', 'POST'])
@login_required
@role_required('nauczyciel')
def dodaj_termin():
    klasy = Klasa.query.all()
    if request.method == 'POST':
        tytul = request.form.get('tytul')
        try:
            data = datetime.strptime(request.form.get('data'), '%Y-%m-%d').date()
        except (ValueError, TypeError):
            flash('Nieprawidłowy format daty.', 'danger')
            return render_template('form_termin.html', user=current_user, klasy=klasy)
            
        klasa_id_str = request.form.get('klasa_id') 
        klasa_id = None
        if klasa_id_str and klasa_id_str != 'None':
            try:
                klasa_id = int(klasa_id_str)
            except ValueError:
                klasa_id = None 
        
        termin = Termin(tytul=tytul, data=data, klasa_id=klasa_id, autor_id=current_user.id)
        
        try:
            db.session.add(termin)
            db.session.commit()
            flash('Termin został pomyślnie dodany.', 'success')
            return redirect(url_for('terminarz'))
        except Exception as e:
            db.session.rollback()
            flash(f'Błąd dodawania terminu: {e}', 'danger')
    
    return render_template('form_termin.html', user=current_user, klasy=klasy)


# --- WIDOKI ADMINA ---

@app.route('/admin/dashboard')
@login_required
@role_required('admin')
def admin_dashboard():
    return render_template('admin_dashboard.html', user=current_user)

@app.route('/admin/uzytkownicy')
@login_required
@role_required('admin')
def admin_lista_uzytkownikow():
    users = Uzytkownik.query.all()
    klasy = {k.id: k.nazwa for k in Klasa.query.all()}
    return render_template('admin_lista_uzytkownikow.html', user=current_user, users=users, klasy=klasy)


@app.route('/admin/uzytkownik/dodaj', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def admin_dodaj_uzytkownika():
    klasy = Klasa.query.all()
    
    if request.method == 'POST':
        imie = request.form.get('imie')
        nazwisko = request.form.get('nazwisko')
        login = request.form.get('login')
        haslo = request.form.get('haslo')
        rola = request.form.get('rola')
        klasa_id_str = request.form.get('klasa_id') 
        
        klasa_id = None
        if klasa_id_str and klasa_id_str != 'None':
            try:
                klasa_id = int(klasa_id_str)
            except ValueError:
                klasa_id = None

        if Uzytkownik.query.filter_by(login=login).first():
            flash(f'Login "{login}" jest już zajęty.', 'danger')
            return render_template('admin_dodaj_uzytkownika.html', user=current_user, klasy=klasy)

        if rola == 'uczen' and not klasa_id:
            flash('Uczeń musi być przypisany do klasy.', 'danger')
            return render_template('admin_dodaj_uzytkownika.html', user=current_user, klasy=klasy)

        klasa_do_przypisania = klasa_id if rola == 'uczen' and klasa_id else None

        nowy_uzytkownik = Uzytkownik(
            login=login, 
            imie=imie, 
            nazwisko=nazwisko, 
            rola=rola,
            klasa_id=klasa_do_przypisania
        )
        
        nowy_uzytkownik.set_password(haslo)

        try:
            db.session.add(nowy_uzytkownik)
            db.session.commit()
            flash(f'Użytkownik {imie} {nazwisko} ({rola.upper()}) został pomyślnie dodany.', 'success')
            return redirect(url_for('admin_lista_uzytkownikow'))
        except Exception as e:
            db.session.rollback()
            flash(f'Wystąpił błąd podczas zapisywania użytkownika: {e}', 'danger')

    return render_template('admin_dodaj_uzytkownika.html', user=current_user, klasy=klasy)

@app.route('/admin/uzytkownik/usun/<int:uzytkownik_id>', methods=['POST'])
@login_required
@role_required('admin')
def admin_usun_uzytkownika(uzytkownik_id):
    user_to_delete = Uzytkownik.query.get_or_404(uzytkownik_id)
    
    if user_to_delete.id == current_user.id:
        flash('Nie możesz usunąć własnego konta administratora.', 'danger')
        return redirect(url_for('admin_lista_uzytkownikow'))
        
    try:
        # Usuwanie referencji dla Nauczyciela/Admina
        if user_to_delete.rola in ['nauczyciel', 'admin']:
            Przedmiot.query.filter_by(nauczyciel_id=user_to_delete.id).update({'nauczyciel_id': None})
            Klasa.query.filter_by(wychowawca_id=user_to_delete.id).update({'wychowawca_id': None})
            Frekwencja.query.filter_by(nauczyciel_id=user_to_delete.id).delete()
            Ocena.query.filter_by(nauczyciel_id=user_to_delete.id).delete()
            db.session.flush() 

        db.session.delete(user_to_delete)
        db.session.commit()
        flash('Użytkownik usunięty pomyślnie.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Błąd podczas usuwania użytkownika: {e}', 'danger')
    
    return redirect(url_for('admin_lista_uzytkownikow'))


@app.route('/admin/klasy/dodaj', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def admin_dodaj_klase():
    nauczyciele = Uzytkownik.query.filter(Uzytkownik.rola.in_(['nauczyciel', 'admin'])).order_by(Uzytkownik.nazwisko).all()
    
    if request.method == 'POST':
        nazwa = request.form.get('nazwa')
        wychowawca_id_str = request.form.get('wychowawca_id')
        wychowawca_id = int(wychowawca_id_str) if wychowawca_id_str and wychowawca_id_str != 'None' else None
        
        if Klasa.query.filter_by(nazwa=nazwa).first():
            flash(f'Klasa o nazwie "{nazwa}" już istnieje.', 'danger')
            return render_template('admin_dodaj_klase.html', user=current_user, nauczyciele=nauczyciele)

        nowa_klasa = Klasa(nazwa=nazwa, wychowawca_id=wychowawca_id)
        
        try:
            db.session.add(nowa_klasa)
            db.session.commit()
            flash(f'Klasa {nazwa} została pomyślnie dodana.', 'success')
            return redirect(url_for('admin_zarzadzaj_przedmiotami'))
        except Exception as e:
            db.session.rollback()
            flash(f'Błąd dodawania klasy: {e}', 'danger')

    return render_template('admin_dodaj_klase.html', user=current_user, nauczyciele=nauczyciele)


@app.route('/admin/przedmioty/zarzadzaj', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def admin_zarzadzaj_przedmiotami():
    przedmioty = Przedmiot.query.all()
    nauczyciele = Uzytkownik.query.filter(Uzytkownik.rola.in_(['nauczyciel', 'admin'])).order_by(Uzytkownik.nazwisko).all()
    klasy = Klasa.query.all()
    
    if request.method == 'POST':
        action = request.form.get('action')
        
        try:
            if action == 'dodaj_przedmiot':
                nazwa = request.form.get('nazwa_przedmiotu')
                if Przedmiot.query.filter_by(nazwa=nazwa).first():
                    flash('Przedmiot o tej nazwie już istnieje.', 'danger')
                else:
                    nowy = Przedmiot(nazwa=nazwa)
                    db.session.add(nowy)
                    db.session.commit()
                    flash('Przedmiot dodany.', 'success')
                
            elif action == 'usun_przedmiot':
                przedmiot_id = request.form.get('przedmiot_id')
                przedmiot = Przedmiot.query.get_or_404(przedmiot_id)
                db.session.delete(przedmiot)
                db.session.commit()
                flash('Przedmiot usunięty.', 'success')

            elif action == 'przypisz_nauczyciela':
                przedmiot_id = request.form.get('przedmiot_id')
                nauczyciel_id_str = request.form.get('nauczyciel_id') 
                nauczyciel_id = int(nauczyciel_id_str) if nauczyciel_id_str and nauczyciel_id_str != 'None' else None
                
                przedmiot = Przedmiot.query.get_or_404(przedmiot_id)
                przedmiot.nauczyciel_id = nauczyciel_id
                db.session.commit()
                flash('Nauczyciel przypisany pomyślnie.', 'success')
                
            elif action == 'zarzadzaj_klasami':
                przedmiot_id = request.form.get('przedmiot_id')
                
                # KLUCZOWA POPRAWKA: Użycie getlist() do pobrania wszystkich zaznaczonych checkboxów
                wybrane_klasy_ids = [int(cid) for cid in request.form.getlist('klasy_ids') if cid] 
                
                przedmiot = Przedmiot.query.get_or_404(przedmiot_id)
                
                # Wymiana obiektów w relacji, SQLAlchemy obsługuje tabelę pośrednią
                przedmiot.klasy_przedmiotu = Klasa.query.filter(Klasa.id.in_(wybrane_klasy_ids)).all()
                
                db.session.commit()
                flash(f'Klasy dla przedmiotu {przedmiot.nazwa} zaktualizowane.', 'success')
            
        except Exception as e:
            db.session.rollback()
            flash(f'Wystąpił błąd podczas operacji: {e}', 'danger')
            
        return redirect(url_for('admin_zarzadzaj_przedmiotami'))
            
    return render_template('admin_zarzadzaj_przedmiotami.html', 
                           user=current_user, 
                           przedmioty=przedmioty, 
                           nauczyciele=nauczyciele,
                           klasy=klasy)


# --- API (ENDPOINTY) ---

@app.route('/api/klasa/<int:klasa_id>/uczniowie', methods=['GET'])
@login_required
def api_uczniowie_klasy(klasa_id):
    if current_user.rola not in ['nauczyciel', 'admin']:
        return jsonify({'error': 'Brak uprawnień'}), 403

    uczniowie = Uzytkownik.query.filter_by(klasa_id=klasa_id, rola='uczen').order_by(Uzytkownik.nazwisko).all()
    uczniowie_list = [u.to_dict() for u in uczniowie]
    
    return jsonify(uczniowie_list)


# --- Uruchomienie aplikacji ---

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        # Inicjalizacja admina (jeśli nie istnieje)
        if not Uzytkownik.query.filter_by(rola='admin').first():
            admin = Uzytkownik(login='admin', imie='Jan', nazwisko='Kowalski', rola='admin')
            admin.set_password('admin')
            db.session.add(admin)
            db.session.commit()
            print("Utworzono domyślnego administratora (login: admin, hasło: admin)")
            
    app.run(debug=True, host='127.0.0.1')