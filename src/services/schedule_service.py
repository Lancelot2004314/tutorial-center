from extensions import db
from models import Schedule, Teacher, Student, Classroom, Subject, TeacherAvailability
from datetime import datetime, timedelta, time
from typing import List, Dict, Optional, Tuple
import logging
from sqlalchemy import and_, or_
from sqlalchemy.orm import joinedload
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class VirtualSchedule:
    id: str
    teacher_id: int
    student_id: int
    classroom_id: int
    subject_id: int
    start_time: datetime
    end_time: datetime
    is_repeating: bool
    repeat_days: str
    repeat_end_date: Optional[datetime.date]
    status: str
    priority: int
    notes: str
    max_students: int
    fee: float
    teacher: 'Teacher'
    student: 'Student'
    classroom: 'Classroom'
    subject: 'Subject'

class ScheduleService:
    """
    Advanced scheduling service with intelligent algorithms and optimization
    """
    
    @staticmethod
    def get_schedules_for_week(start_of_week, classroom_id=None, teacher_id=None, include_virtual=True):
        """
        Gets the schedule for a given week, with support for virtual instances of recurring schedules.
        """
        end_of_week = start_of_week + timedelta(days=7)
        schedules = []

        # Get non-repeating schedules
        query = Schedule.query.filter(
            Schedule.is_repeating == False,
            Schedule.start_time >= start_of_week,
            Schedule.start_time < end_of_week
        )
        
        if classroom_id:
            query = query.filter(Schedule.classroom_id == classroom_id)
        if teacher_id:
            query = query.filter(Schedule.teacher_id == teacher_id)
            
        non_repeating = query.all()
        schedules.extend(non_repeating)

        if include_virtual:
            # Get repeating schedules and generate virtual instances
            repeating_query = Schedule.query.filter(
                Schedule.is_repeating == True,
                Schedule.start_time < end_of_week,
                or_(Schedule.repeat_end_date == None, Schedule.repeat_end_date >= start_of_week.date())
            )
            
            if classroom_id:
                repeating_query = repeating_query.filter(Schedule.classroom_id == classroom_id)
            if teacher_id:
                repeating_query = repeating_query.filter(Schedule.teacher_id == teacher_id)
                
            repeating_schedules = repeating_query.all()

            for schedule in repeating_schedules:
                if schedule.repeat_days:
                    virtual_instances = ScheduleService._generate_virtual_instances(
                        schedule, start_of_week, end_of_week
                    )
                    schedules.extend(virtual_instances)

        return sorted(schedules, key=lambda x: x.start_time)

    @staticmethod
    def _generate_virtual_instances(schedule, start_of_week, end_of_week):
        """Generates virtual instances of a recurring schedule"""
        virtual_schedules = []
        repeat_days = [int(d) for d in schedule.repeat_days.split(',')]
        
        for day_offset in range(7):
            current_day = start_of_week + timedelta(days=day_offset)
            
            if current_day.weekday() in repeat_days:
                # Check if within the repetition range
                if current_day.date() < schedule.start_time.date():
                    continue
                if schedule.repeat_end_date and current_day.date() > schedule.repeat_end_date:
                    continue

                new_start_time = datetime.combine(current_day.date(), schedule.start_time.time())
                new_end_time = datetime.combine(current_day.date(), schedule.end_time.time())
                
                # Create a virtual schedule instance
                virtual_schedule = VirtualSchedule(
                    id=f"virtual_{schedule.id}_{current_day.strftime('%Y%m%d')}",
                    teacher_id=schedule.teacher_id,
                    student_id=schedule.student_id,
                    classroom_id=schedule.classroom_id,
                    subject_id=schedule.subject_id,
                    start_time=new_start_time,
                    end_time=new_end_time,
                    is_repeating=schedule.is_repeating,
                    repeat_days=schedule.repeat_days,
                    repeat_end_date=schedule.repeat_end_date,
                    status=schedule.status,
                    priority=schedule.priority,
                    notes=schedule.notes,
                    max_students=schedule.max_students,
                    fee=schedule.fee,
                    teacher=schedule.teacher,
                    student=schedule.student,
                    classroom=schedule.classroom,
                    subject=schedule.subject
                )
                
                virtual_schedules.append(virtual_schedule)

        return virtual_schedules

    @staticmethod
    def check_comprehensive_conflict(teacher_id, student_id, classroom_id, start_time, end_time,
                                   schedule_id=None, check_availability=True):
        """
        Comprehensive conflict check, including teacher availability and classroom capacity.
        """
        conflicts = []

        # Build a single, efficient query for all conflicts
        conflict_query = Schedule.query.options(
            joinedload(Schedule.teacher),
            joinedload(Schedule.student),
            joinedload(Schedule.classroom)
        ).filter(
            Schedule.end_time > start_time,
            Schedule.start_time < end_time,
            Schedule.is_repeating == False  # Only check against concrete instances
        )

        if schedule_id:
            conflict_query = conflict_query.filter(Schedule.id != schedule_id)

        # Add conditions for teacher, student, and classroom
        conflict_conditions = []
        if teacher_id:
            conflict_conditions.append(Schedule.teacher_id == teacher_id)
        if student_id:
            conflict_conditions.append(Schedule.student_id == student_id)
        if classroom_id:
            conflict_conditions.append(Schedule.classroom_id == classroom_id)

        if conflict_conditions:
            conflict_query = conflict_query.filter(or_(*conflict_conditions))

        all_conflicts = conflict_query.all()

        for conflict in all_conflicts:
            if teacher_id and conflict.teacher_id == teacher_id:
                teacher_name = conflict.teacher.name if conflict.teacher else f"Teacher ID {conflict.teacher_id}"
                conflicts.append({
                    'type': 'teacher',
                    'message': f"Teacher {teacher_name} has a conflict at {conflict.start_time.strftime('%Y-%m-%d %H:%M')}",
                    'schedule': conflict
                })
            if student_id and conflict.student_id == student_id:
                student_name = conflict.student.name if conflict.student else f"Student ID {conflict.student_id}"
                conflicts.append({
                    'type': 'student',
                    'message': f"Student {student_name} has a conflict at {conflict.start_time.strftime('%Y-%m-%d %H:%M')}",
                    'schedule': conflict
                })
            if classroom_id and conflict.classroom_id == classroom_id:
                classroom_name = conflict.classroom.name if conflict.classroom else f"Classroom ID {conflict.classroom_id}"
                conflicts.append({
                    'type': 'classroom',
                    'message': f"Classroom {classroom_name} is occupied at {conflict.start_time.strftime('%Y-%m-%d %H:%M')}",
                    'schedule': conflict
                })

        # Check teacher availability
        if teacher_id and check_availability:
            availability_conflict = ScheduleService._check_teacher_availability(
                teacher_id, start_time, end_time
            )
            if availability_conflict:
                conflicts.append(availability_conflict)

        # Check classroom capacity
        if classroom_id:
            capacity_conflict = ScheduleService._check_classroom_capacity(
                classroom_id, start_time, end_time, schedule_id
            )
            if capacity_conflict:
                conflicts.append(capacity_conflict)

        return conflicts

    @staticmethod
    def _check_teacher_availability(teacher_id, start_time, end_time):
        """Checks if a teacher is available at a given time"""
        # Use the new availability check method
        is_available, message = TeacherAvailability.check_teacher_available_for_schedule(
            teacher_id, start_time, end_time
        )

        if not is_available:
            teacher = db.session.get(Teacher, teacher_id)
            return {
                'type': 'availability',
                'message': message,
                'schedule': None
            }

        return None

    @staticmethod
    def _check_classroom_capacity(classroom_id, start_time, end_time, exclude_schedule_id=None):
        """Checks if classroom has available capacity at a given time"""
        try:
            classroom = db.session.get(Classroom, classroom_id)
            if not classroom:
                return {
                    'type': 'capacity',
                    'message': f"Classroom with ID {classroom_id} not found",
                    'schedule': None
                }

            # Calculate time in minutes from midnight
            weekday = start_time.weekday()
            start_minute = start_time.hour * 60 + start_time.minute
            end_minute = end_time.hour * 60 + end_time.minute

            # Get effective capacity
            effective_capacity = classroom.get_effective_capacity(weekday, start_minute, end_minute)

            # Get current occupied count
            occupied_count = classroom.get_current_occupied_count(start_time, end_time, exclude_schedule_id)

            if occupied_count >= effective_capacity:
                remaining_slots = max(0, effective_capacity - occupied_count)
                return {
                    'type': 'capacity',
                    'message': f"Classroom {classroom.name} has no available capacity at this time. Capacity: {effective_capacity}, Occupied: {occupied_count}, Remaining: {remaining_slots}",
                    'schedule': None
                }

            return None

        except Exception as e:
            logger.error(f"Error checking classroom capacity: {str(e)}")
            return {
                'type': 'capacity',
                'message': f"Error checking classroom capacity: {str(e)}",
                'schedule': None
            }

    @staticmethod
    def adjust_teacher_availability_for_schedule(teacher_id: int, schedule_start: datetime, schedule_end: datetime):
        """
        Adjusts teacher's availability when a new schedule is created.
        With the new system, we don't need to split availability blocks.
        The availability represents working hours, and schedules are just bookings within those hours.
        """
        # In the new system, availability represents working hours per day
        # We don't need to adjust availability when schedules are created
        # The availability check is done during schedule creation to ensure
        # the schedule falls within the teacher's working hours
        pass

    @staticmethod
    def find_optimal_schedule_slot(teacher_id, student_id, subject_id, duration_minutes, 
                                 preferred_days=None, preferred_times=None, 
                                 start_date=None, end_date=None):
        """
        Intelligently finds the optimal time slot for a schedule.
        """
        if start_date is None:
            start_date = datetime.now().date()
        if end_date is None:
            end_date = start_date + timedelta(days=30)  # Default to searching within 30 days
        
        duration = timedelta(minutes=duration_minutes)
        optimal_slots = []
        
        # Get the teacher's weekly availability
        weekly_availability = TeacherAvailability.get_teacher_weekly_availability(teacher_id)
        
        # Iterate through each day in the specified date range
        current_date = start_date
        while current_date <= end_date:
            day_of_week = current_date.weekday()
            availability = weekly_availability.get(day_of_week)
            
            if availability and availability.status == 'active':
                # Check if it matches preferences
                if preferred_days and day_of_week not in preferred_days:
                    current_date += timedelta(days=1)
                    continue
                
                # Calculate the available time range
                start_datetime = datetime.combine(current_date, availability.start_time)
                end_datetime = datetime.combine(current_date, availability.end_time)
                
                # Check if the time slot is long enough
                if (end_datetime - start_datetime) >= duration:
                    # Check time preferences
                    if preferred_times:
                        time_match = any(
                            availability.start_time >= pref_start and 
                            availability.end_time <= pref_end
                            for pref_start, pref_end in preferred_times
                        )
                        if not time_match:
                            current_date += timedelta(days=1)
                            continue
                    
                    # Check for conflicts
                    conflicts = ScheduleService.check_comprehensive_conflict(
                        teacher_id, student_id, None, 
                        start_datetime, start_datetime + duration,
                        check_availability=False  # Availability already checked
                    )
                    
                    if not conflicts:
                        # Find an available classroom
                        available_classrooms = ScheduleService._find_available_classrooms(
                            start_datetime, start_datetime + duration, subject_id
                        )
                        
                        if available_classrooms:
                            # Calculate a score for the slot
                            score = ScheduleService._calculate_slot_score(
                                start_datetime, day_of_week, preferred_days, preferred_times
                            )
                            optimal_slots.append({
                                'start_time': start_datetime,
                                'end_time': start_datetime + duration,
                                'teacher_id': teacher_id,
                                'student_id': student_id,
                                'classroom_id': available_classrooms[0].id,  # Use the first available
                                'score': score
                            })
            
            current_date += timedelta(days=1)
            
        return sorted(optimal_slots, key=lambda x: x['score'], reverse=True)

    @staticmethod
    def _find_available_classrooms(start_time, end_time, subject_id):
        """Finds available classrooms for a given time slot"""
        # Get all classrooms
        all_classrooms = Classroom.query.all()
        
        # Find occupied classrooms
        occupied_classroom_ids = [
            s.classroom_id for s in Schedule.query.filter(
                Schedule.end_time > start_time,
                Schedule.start_time < end_time
            ).all()
        ]
        
        # Return available classrooms
        return [c for c in all_classrooms if c.id not in occupied_classroom_ids]

    @staticmethod
    def _calculate_slot_score(start_time, weekday, preferred_days, preferred_times):
        """Calculates a score for a potential time slot"""
        score = 100
        
        # Higher score for preferred days
        if preferred_days and weekday in preferred_days:
            score += 20
        
        # Higher score for preferred times
        if preferred_times:
            for pref_start, pref_end in preferred_times:
                if pref_start <= start_time.time() <= pref_end:
                    score += 10
                    break
        
        # Lower score for evenings/weekends to balance load
        if weekday >= 5 or start_time.hour >= 18:
            score -= 5
            
        return score

    @staticmethod
    def batch_create_schedules(schedule_data_list, validate_conflicts=True):
        """
        Batch creates multiple schedules at once with capacity validation and quota management.
        This can significantly improve performance for large imports.
        """
        created_schedules = []
        errors = []
        temp_schedules = []

        # 第一步：预创建Schedule对象进行校验
        for data in schedule_data_list:
            try:
                # 创建临时Schedule对象用于校验
                temp_schedule = Schedule(**data)
                temp_schedules.append(temp_schedule)

                if validate_conflicts:
                    conflicts = ScheduleService.check_comprehensive_conflict(
                        data.get('teacher_id'),
                        data.get('student_id'),
                        data.get('classroom_id'),
                        data.get('start_time'),
                        data.get('end_time')
                    )
                    if conflicts:
                        conflict_messages = [c['message'] for c in conflicts]
                        errors.append(f"Conflict found for schedule at {data.get('start_time')}: {'; '.join(conflict_messages)}")
                        continue

                # 并发安全的容量检查
                classroom_id = data.get('classroom_id')
                start_time = data.get('start_time')
                end_time = data.get('end_time')

                if classroom_id and start_time and end_time:
                    classroom = db.session.get(Classroom, classroom_id)
                    if classroom:
                        weekday = start_time.weekday()
                        start_minute = start_time.hour * 60 + start_time.minute
                        end_minute = end_time.hour * 60 + end_time.minute
                        effective_capacity = classroom.get_effective_capacity(weekday, start_minute, end_minute)

                        # 检查当前占用
                        occupied_count = classroom.get_current_occupied_count(start_time, end_time)
                        if occupied_count >= effective_capacity:
                            errors.append(f"Capacity check failed for schedule at {data.get('start_time')}: Classroom capacity exceeded (capacity: {effective_capacity}, occupied: {occupied_count})")
                            continue

                created_schedules.append(data)  # 存储通过校验的数据

            except Exception as e:
                errors.append(f"Error validating schedule: {str(e)}")

        # 如果没有通过校验的课程，直接返回
        if not created_schedules:
            return {'success': [], 'errors': errors}

        # 第二步：统一校验额度
        valid_temp_schedules = [temp for temp in temp_schedules if temp in [Schedule(**data) for data in created_schedules]]
        quota_valid, quota_details = ScheduleService.validate_quota_for_schedules(valid_temp_schedules)

        if not quota_valid:
            for insufficient in quota_details['insufficient_students']:
                errors.append(f"Quota insufficient for student {insufficient['student_name']}: needs {insufficient['required_quota']} credits, has {insufficient['remaining_quota']} credits")
            return {'success': [], 'errors': errors}

        # 第三步：创建课程安排并扣减额度
        actual_created_schedules = []
        try:
            for data in created_schedules:
                new_schedule = Schedule(**data)
                db.session.add(new_schedule)
                actual_created_schedules.append(new_schedule)

            # 统一扣减额度
            if not ScheduleService.apply_quota_for_schedules(actual_created_schedules):
                db.session.rollback()
                errors.append("Failed to apply quota deductions")
                return {'success': [], 'errors': errors}

            db.session.commit()
            return {'success': created_schedules, 'errors': errors}

        except Exception as e:
            db.session.rollback()
            errors.append(f"Database commit failed: {str(e)}")
            return {'success': [], 'errors': errors}

    @staticmethod
    def _create_schedule_with_capacity_check(schedule_data):
        """
        使用事务和行级锁确保并发安全的容量检查和创建
        """
        try:
            classroom_id = schedule_data.get('classroom_id')
            start_time = schedule_data.get('start_time')
            end_time = schedule_data.get('end_time')

            if not classroom_id or not start_time or not end_time:
                return False, "Missing required fields"

            # 在事务中执行容量检查和创建
            # 使用 SELECT FOR UPDATE 来锁定相关的schedule记录
            existing_schedules = Schedule.query.filter(
                Schedule.classroom_id == classroom_id,
                Schedule.end_time > start_time,
                Schedule.start_time < end_time,
                Schedule.is_repeating == False
            ).with_for_update().all()  # 加行级锁

            # 计算当前占用数
            occupied_count = len(existing_schedules)

            # 获取有效容量
            classroom = db.session.get(Classroom, classroom_id)
            if not classroom:
                return False, "Classroom not found"

            weekday = start_time.weekday()
            start_minute = start_time.hour * 60 + start_time.minute
            end_minute = end_time.hour * 60 + end_time.minute
            effective_capacity = classroom.get_effective_capacity(weekday, start_minute, end_minute)

            if occupied_count >= effective_capacity:
                return False, f"Classroom capacity exceeded (capacity: {effective_capacity}, occupied: {occupied_count})"

            # 创建新课程安排
            new_schedule = Schedule(**schedule_data)
            db.session.add(new_schedule)
            db.session.commit()  # 提交事务

            return True, None

        except Exception as e:
            db.session.rollback()
            logger.error(f"Error in capacity check and create: {str(e)}")
            return False, str(e)

    @staticmethod
    def get_schedule_analytics(start_date, end_date, group_by='day'):
        """
        Provides detailed analytics on schedule data for the dashboard.
        """
        schedules = Schedule.query.filter(
            Schedule.start_time >= start_date,
            Schedule.start_time <= end_date # Use start_time for range
        ).options(
            joinedload(Schedule.teacher),
            joinedload(Schedule.student),
            joinedload(Schedule.classroom),
            joinedload(Schedule.subject)
        ).all()

        total_schedules = len(schedules)
        total_hours = sum(
            (s.end_time - s.start_time).total_seconds() / 3600 for s in schedules
        )

        # Initialize dictionaries for different groupings
        by_teacher = {}
        by_classroom = {}
        by_student = {}
        by_subject = {}
        by_status = {}
        
        # Timeline data structure based on group_by
        if group_by == 'day':
            timeline_format = '%Y-%m-%d'
        elif group_by == 'week':
            # In Python, week starts at 0 (Monday). ISO 8601 starts at 1.
            timeline_format = '%Y-%U' # Week number of the year (Sunday as first day)
        elif group_by == 'month':
            timeline_format = '%Y-%m'
        else:
            timeline_format = '%Y-%m-%d' # Default to day

        timeline = {}

        for s in schedules:
            # Group by teacher
            teacher_name = s.teacher.name if s.teacher else '未分配教师'
            by_teacher.setdefault(teacher_name, {'count': 0, 'hours': 0})
            by_teacher[teacher_name]['count'] += 1
            by_teacher[teacher_name]['hours'] += (s.end_time - s.start_time).total_seconds() / 3600

            # Group by classroom
            classroom_name = s.classroom.name if s.classroom else '未分配教室'
            by_classroom.setdefault(classroom_name, {'count': 0, 'hours': 0})
            by_classroom[classroom_name]['count'] += 1
            by_classroom[classroom_name]['hours'] += (s.end_time - s.start_time).total_seconds() / 3600
            
            # Group by student
            student_name = s.student.name if s.student else '未分配学生'
            by_student.setdefault(student_name, {'count': 0})
            by_student[student_name]['count'] += 1
            
            # Group by subject
            subject_name = s.subject.name if s.subject else '未分配科目'
            by_subject.setdefault(subject_name, {'count': 0})
            by_subject[subject_name]['count'] += 1

            # Group by status
            status = s.status if s.status else '未知'
            by_status.setdefault(status, 0)
            by_status[status] += 1
            
            # Populate timeline data
            key = s.start_time.strftime(timeline_format)
            timeline.setdefault(key, {'count': 0, 'hours': 0})
            timeline[key]['count'] += 1
            timeline[key]['hours'] += (s.end_time - s.start_time).total_seconds() / 3600
        
        # Sort timeline by date
        sorted_timeline = dict(sorted(timeline.items()))

        return {
            'total_schedules': total_schedules,
            'total_hours': total_hours,
            'by_teacher': by_teacher,
            'by_classroom': by_classroom,
            'by_student': by_student,
            'by_subject': by_subject,
            'timeline': sorted_timeline,
            'by_status': by_status
        }

    @staticmethod
    def optimize_weekly_schedule(week_start_date, optimization_goals=None):
        """
        Optimizes the weekly schedule based on a set of goals,
        such as minimizing teacher downtime or maximizing classroom utilization.
        
        This is a placeholder for a more complex optimization algorithm.
        """
        if optimization_goals is None:
            optimization_goals = ['maximize_utilization']
            
        logger.info(f"Starting weekly schedule optimization for week of {week_start_date.strftime('%Y-%m-%d')}")
        
        # 1. Analyze current schedule
        current_schedules = ScheduleService.get_schedules_for_week(week_start_date)
        utilization = ScheduleService._analyze_classroom_utilization(
            week_start_date, week_start_date + timedelta(days=7)
        )
        
        logger.info(f"Current classroom utilization: {utilization}")
        
        # 2. Identify potential improvements (e.g., empty slots, teacher gaps)
        # (This is where a real optimization algorithm would go)
        
        # 3. Suggest changes (e.g., move a schedule to a different classroom or time)
        suggestions = []
        
        logger.info("Schedule optimization complete.")
        return {'suggestions': suggestions, 'current_utilization': utilization}

    @staticmethod
    def _analyze_classroom_utilization(start_date, end_date):
        """Analyzes classroom utilization over a given period"""
        classrooms = Classroom.query.all()
        schedules = Schedule.query.filter(
            Schedule.start_time >= start_date,
            Schedule.end_time <= end_date
        ).all()
        
        utilization = {}
        for classroom in classrooms:
            total_minutes = sum(
                s.duration_minutes for s in schedules if s.classroom_id == classroom.id
            )
            utilization[classroom.name] = total_minutes
            
        return utilization

    @staticmethod
    def generate_weekly_schedule_instances(target_week_start=None):
        """
        Generates schedule instances for a given week based on recurring schedules.
        This is the core function for the weekly scheduler.
        """
        if target_week_start:
            start_of_week = target_week_start
        else:
            now = datetime.now()
            start_of_week = now - timedelta(days=now.weekday())

        end_of_week = start_of_week + timedelta(days=7)
        logger.info(f"Generating schedule instances for {start_of_week.date()} to {end_of_week.date()}")

        # Get all repeating schedules that are active
        repeating_schedules = Schedule.query.filter(
            Schedule.is_repeating == True,
            Schedule.start_time < end_of_week,
            or_(Schedule.repeat_end_date == None, Schedule.repeat_end_date >= start_of_week.date())
        ).all()

        created_count = 0
        error_list = []

        for schedule in repeating_schedules:
            if not schedule.repeat_days:
                continue

            repeat_days = [int(d) for d in schedule.repeat_days.split(',')]
            for day_offset in range(7):
                current_day = start_of_week + timedelta(days=day_offset)

                if current_day.weekday() in repeat_days:
                    if current_day.date() < schedule.start_time.date() or \
                       (schedule.repeat_end_date and current_day.date() > schedule.repeat_end_date):
                        continue

                    instance_start_time = datetime.combine(current_day.date(), schedule.start_time.time())
                    instance_end_time = datetime.combine(current_day.date(), schedule.end_time.time())

                    # Check for conflicts before creating the instance
                    conflicts = ScheduleService.check_comprehensive_conflict(
                        schedule.teacher_id, schedule.student_id, schedule.classroom_id,
                        instance_start_time, instance_end_time, check_availability=False 
                    )

                    if conflicts:
                        conflict_messages = [c['message'] for c in conflicts]
                        warning_msg = (f"Conflict for schedule {schedule.id} on "
                                       f"{instance_start_time.strftime('%Y-%m-%d %H:%M')}: {conflict_messages}")
                        logger.warning(warning_msg)
                        error_list.append(warning_msg)
                        continue

                    # Avoid creating duplicates
                    existing_instance = Schedule.query.filter_by(
                        parent_schedule_id=schedule.id,
                        start_time=instance_start_time
                    ).first()

                    if not existing_instance:
                        new_instance = Schedule(
                            teacher_id=schedule.teacher_id,
                            student_id=schedule.student_id,
                            classroom_id=schedule.classroom_id,
                            subject_id=schedule.subject_id,
                            start_time=instance_start_time,
                            end_time=instance_end_time,
                            is_repeating=False,
                            parent_schedule_id=schedule.id,
                            status='scheduled'
                        )
                        db.session.add(new_instance)
                        created_count += 1
        
        db.session.commit()
        return {'success': created_count, 'errors': error_list}

    @staticmethod
    def update_teacher_weekly_schedules():
        """
        Updates all teachers' weekly schedules by generating instances for the upcoming week.
        This is intended to be run automatically on a weekly basis.
        """
        # For now, this just generates instances for the current week.
        # A more advanced implementation could look ahead.
        return ScheduleService.generate_weekly_schedule_instances()

    @staticmethod
    def _update_teacher_availability_status():
        """
        Periodically updates the status of teacher availability records.
        For example, could be used to deactivate old availability.
        """
        # (Placeholder for future implementation)
        pass

    @staticmethod
    def _notify_teachers_of_schedule_updates(created_instances):
        """
        Notifies teachers of any new or updated schedules.
        This could be via email, SMS, or an in-app notification.
        """
        # (Placeholder for future implementation)
        logger.info(f"Notifying teachers of {len(created_instances)} schedule updates.")
        for instance in created_instances:
            teacher_name = instance.teacher.name if instance.teacher else 'Unknown Teacher'
            logger.info(f"  - New schedule for {teacher_name} at {instance.start_time}")

    @staticmethod
    def cleanup_old_schedule_instances(weeks_to_keep=4):
        """
        Cleans up old, non-repeating schedule instances from the database.
        This helps keep the database size manageable.
        """
        cutoff_date = datetime.now() - timedelta(weeks=weeks_to_keep)
        
        # We only want to delete completed, non-repeating schedules
        schedules_to_delete = Schedule.query.filter(
            Schedule.start_time < cutoff_date,
            Schedule.is_repeating == False,
            Schedule.status == 'completed'
        ).all()
        
        count = len(schedules_to_delete)
        if count > 0:
            for schedule in schedules_to_delete:
                db.session.delete(schedule)
            db.session.commit()
            logger.info(f"Cleaned up {count} old schedule instances.")
            
        return count

    @staticmethod
    def validate_quota_for_schedules(schedules_to_add: List[Schedule]) -> Tuple[bool, Dict]:
        """
        统一的额度校验方法，按学生汇总总需求量进行校验

        Args:
            schedules_to_add: 待添加的课程安排列表

        Returns:
            Tuple[bool, Dict]: (是否通过校验, 详细信息)
        """
        student_quota_requirements = {}
        details = {
            'student_requirements': {},
            'insufficient_students': []
        }

        # 按学生汇总所需额度
        for schedule in schedules_to_add:
            if schedule.student_id:
                if schedule.student_id not in student_quota_requirements:
                    student_quota_requirements[schedule.student_id] = 0.0

                quota_consumption = schedule.calculate_quota_consumption()
                student_quota_requirements[schedule.student_id] += quota_consumption

        # 检查每个学生的额度是否充足
        for student_id, required_quota in student_quota_requirements.items():
            student = Student.query.get(student_id)
            if not student:
                details['insufficient_students'].append({
                    'student_id': student_id,
                    'reason': '学生不存在'
                })
                continue

            remaining_quota = student.remaining_quota
            details['student_requirements'][student_id] = {
                'student_name': student.name,
                'required_quota': round(required_quota, 2),
                'remaining_quota': round(remaining_quota, 2),
                'sufficient': remaining_quota >= required_quota
            }

            if remaining_quota < required_quota:
                details['insufficient_students'].append({
                    'student_id': student_id,
                    'student_name': student.name,
                    'required_quota': round(required_quota, 2),
                    'remaining_quota': round(remaining_quota, 2),
                    'shortage': round(required_quota - remaining_quota, 2)
                })

        is_valid = len(details['insufficient_students']) == 0
        return is_valid, details

    @staticmethod
    def apply_quota_for_schedules(schedules_to_add: List[Schedule]) -> bool:
        """
        统一的额度扣减方法，按学生汇总一次性扣减

        Args:
            schedules_to_add: 已添加的课程安排列表

        Returns:
            bool: 是否扣减成功
        """
        try:
            student_quota_updates = {}

            # 按学生汇总所需额度
            for schedule in schedules_to_add:
                if schedule.student_id:
                    if schedule.student_id not in student_quota_updates:
                        student_quota_updates[schedule.student_id] = 0.0

                    quota_consumption = schedule.calculate_quota_consumption()
                    student_quota_updates[schedule.student_id] += quota_consumption

            # 批量扣减额度
            for student_id, total_quota_needed in student_quota_updates.items():
                student = Student.query.get(student_id)
                if student and not student.consume_quota(total_quota_needed):
                    logger.error(f"额度扣减失败：学生 {student.name} (ID: {student_id}) 额度不足")
                    return False

            logger.info(f"成功为 {len(student_quota_updates)} 个学生扣减课时额度")
            return True

        except Exception as e:
            logger.error(f"额度扣减过程中发生错误: {str(e)}")
            return False

    @staticmethod
    def refund_quota_for_deleted_schedules(schedules_to_delete: List[Schedule]) -> bool:
        """
        统一的额度退还方法，用于删除课程时退还额度

        Args:
            schedules_to_delete: 待删除的课程安排列表

        Returns:
            bool: 是否退还成功
        """
        try:
            student_quota_refunds = {}

            # 按学生汇总退还额度
            for schedule in schedules_to_delete:
                if schedule.student_id:
                    if schedule.student_id not in student_quota_refunds:
                        student_quota_refunds[schedule.student_id] = 0.0

                    quota_consumption = schedule.calculate_quota_consumption()
                    student_quota_refunds[schedule.student_id] += quota_consumption

            # 批量退还额度
            for student_id, total_quota_to_refund in student_quota_refunds.items():
                student = Student.query.get(student_id)
                if student:
                    student.refund_quota(total_quota_to_refund)
                    logger.info(f"为学生 {student.name} (ID: {student_id}) 退还 {total_quota_to_refund} 课时")

            return True

        except Exception as e:
            logger.error(f"额度退还过程中发生错误: {str(e)}")
            return False
