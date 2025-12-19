from extensions import db

class RepeatRule(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    schedule_id = db.Column(db.Integer, db.ForeignKey('schedule.id'), nullable=False)
    repeat_days = db.Column(db.String(10), nullable=False)  # e.g. "1,3,5" for Mon, Wed, Fri
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
