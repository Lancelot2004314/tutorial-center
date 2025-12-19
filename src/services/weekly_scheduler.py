import threading
import time
import schedule
from datetime import datetime, timedelta
import logging
import os
from extensions import db

logger = logging.getLogger(__name__)

# Define a lock file path
LOCK_FILE = "scheduler.lock"

class WeeklyScheduler:
    """
    Weekly schedule automatic update scheduler.
    Responsible for managing the periodic generation of class instances and teacher schedule updates.
    """
    
    def __init__(self, app=None):
        self.is_running = False
        self.scheduler_thread = None
        self.app = app
        
    def init_app(self, app):
        """Initialize Flask application"""
        self.app = app
        
    def start(self):
        """Start the weekly scheduler"""
        if self.is_running:
            logger.warning("Weekly scheduler is already running.")
            return
        
        if not self.app:
            logger.error("Flask application not initialized, cannot start scheduler.")
            return
        
        self.is_running = True
        
        # Set scheduled task - runs every Sunday at 11 PM
        schedule.every().sunday.at("23:00").do(self._run_weekly_update)
        
        # Also check once a day to prevent missing it
        schedule.every().day.at("23:30").do(self._check_and_run_if_needed)
        
        # Start background thread
        self.scheduler_thread = threading.Thread(target=self._scheduler_loop, daemon=True)
        self.scheduler_thread.start()
        
        logger.info("Weekly scheduler has been started.")
        
        # Immediately check if an update is needed on startup
        self._check_and_run_if_needed()
    
    def stop(self):
        """Stop the weekly scheduler"""
        self.is_running = False
        schedule.clear()
        logger.info("Weekly scheduler has been stopped.")
    
    def _scheduler_loop(self):
        """Scheduler main loop"""
        while self.is_running:
            try:
                schedule.run_pending()
                time.sleep(60)  # Check every minute
            except Exception as e:
                logger.error(f"Scheduler loop error: {str(e)}")
                time.sleep(60)
    
    def _run_weekly_update(self):
        """Execute weekly update"""
        # Acquire lock
        if os.path.exists(LOCK_FILE):
            logger.info("Scheduler is already running in another process.")
            return
            
        try:
            with open(LOCK_FILE, "w") as f:
                f.write(str(os.getpid()))

            logger.info("Starting periodic weekly schedule update.")
            
            if not self.app:
                logger.error("Flask application not initialized.")
                return {'success': 0, 'errors': ['Flask application not initialized.']}
            
            try:
                with self.app.app_context():
                    # Imports must be within app context
                    from .schedule_service import ScheduleService
                    from models import SchedulerState
                    
                    # Update teacher weekly schedules
                    result = ScheduleService.update_teacher_weekly_schedules()
                    
                    # Record update time
                    self._update_last_run_time()
                    
                    # Clean up old schedule instances
                    cleanup_count = ScheduleService.cleanup_old_schedule_instances()
                    
                    logger.info(f"Weekly update complete - created {result['success']} schedule instances, cleaned up {cleanup_count} old instances.")
                    
                    if result['errors']:
                        logger.warning(f"Encountered {len(result['errors'])} errors during update.")
                        for error in result['errors']:
                            logger.warning(f"Error: {error}")
                    
                    return result
                
            except Exception as e:
                logger.error(f"Weekly update failed: {str(e)}")
                return {'success': 0, 'errors': [str(e)]}
        finally:
            # Release lock
            if os.path.exists(LOCK_FILE):
                os.remove(LOCK_FILE)

    def _get_last_run_time(self):
        with self.app.app_context():
            from models import SchedulerState
            state = SchedulerState.query.first()
            return state.last_update_time if state else None

    def _update_last_run_time(self):
        with self.app.app_context():
            from models import SchedulerState
            state = SchedulerState.query.first()
            if state:
                state.last_update_time = datetime.now()
            else:
                state = SchedulerState(last_update_time=datetime.now())
                db.session.add(state)
            db.session.commit()

    def _check_and_run_if_needed(self):
        """Check if an update needs to be run (to prevent missed tasks)"""
        # Acquire lock
        if os.path.exists(LOCK_FILE):
            logger.info("Scheduler is already running in another process, skipping check.")
            return

        now = datetime.now()
        last_update_time = self._get_last_run_time()
        
        # If never run, or if it has been more than 7 days since the last update, run the update
        if (last_update_time is None or 
            (now - last_update_time).days >= 7):
            
            # Check if it is a new week
            if self._is_new_week(last_update_time):
                logger.info("New week detected, performing schedule update.")
                self._run_weekly_update()
    
    def _is_new_week(self, last_update_time):
        """Check if it is a new week"""
        now = datetime.now()
        
        if last_update_time is None:
            return True
        
        # Get the start time of the current week (Monday)
        current_week_start = now - timedelta(days=now.weekday())
        last_update_week_start = last_update_time - timedelta(days=last_update_time.weekday())
        
        return current_week_start > last_update_week_start
    
    def manual_update(self, target_week_start=None):
        """Manually trigger an update"""
        # Acquire lock
        if os.path.exists(LOCK_FILE):
            logger.warning("A scheduled update is already in progress. Please try again later.")
            return {'success': 0, 'errors': ['A scheduled update is already in progress.']}

        logger.info("Manually triggering weekly schedule update.")
        
        if not self.app:
            logger.error("Flask application not initialized.")
            return {'success': 0, 'errors': ['Flask application not initialized.']}
        
        try:
            with open(LOCK_FILE, "w") as f:
                f.write(str(os.getpid()))

            with self.app.app_context():
                from .schedule_service import ScheduleService
                
                if target_week_start:
                    result = ScheduleService.generate_weekly_schedule_instances(target_week_start)
                else:
                    result = ScheduleService.update_teacher_weekly_schedules()
                
                self._update_last_run_time()
                
                logger.info(f"Manual update complete - created {result['success']} schedule instances.")
                return result
            
        except Exception as e:
            logger.error(f"Manual update failed: {str(e)}")
            return {'success': 0, 'errors': [str(e)]}
        finally:
            # Release lock
            if os.path.exists(LOCK_FILE):
                os.remove(LOCK_FILE)
    
    def get_status(self):
        """Get scheduler status"""
        last_update_time = self._get_last_run_time()
        return {
            'is_running': self.is_running,
            'last_update_time': last_update_time.isoformat() if last_update_time else None,
            'next_scheduled_run': self._get_next_scheduled_run(),
            'days_since_last_update': (datetime.now() - last_update_time).days if last_update_time else None
        }
    
    def _get_next_scheduled_run(self):
        """Get next scheduled run time"""
        try:
            next_run = schedule.next_run()
            return next_run.isoformat() if next_run else None
        except Exception as e:
            logger.error(f"Error getting next scheduled run: {str(e)}")
            return None

# Global scheduler instance
weekly_scheduler = WeeklyScheduler()

def init_weekly_scheduler(app):
    """Initialize the global weekly scheduler"""
    weekly_scheduler.init_app(app)

def start_weekly_scheduler():
    """Start the global weekly scheduler"""
    weekly_scheduler.start()

def stop_weekly_scheduler():
    """Stop the global weekly scheduler"""
    weekly_scheduler.stop()

def get_scheduler_status():
    """Get scheduler status"""
    return weekly_scheduler.get_status()

def manual_weekly_update(target_week_start=None):
    """Manually trigger weekly update"""
    return weekly_scheduler.manual_update(target_week_start) 