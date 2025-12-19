from extensions import db
from datetime import datetime

class SchedulerState(db.Model):
    __tablename__ = 'scheduler_state'
    id = db.Column(db.Integer, primary_key=True)
    last_update_time = db.Column(db.DateTime, nullable=False, default=datetime.utcnow) 