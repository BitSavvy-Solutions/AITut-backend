import logging
import azure.functions as func
from datetime import datetime, timedelta
import os
from pymongo import MongoClient
from typing import List, Dict, Any

def main(myTimer: func.TimerRequest) -> None:
    """
    Timer trigger function that generates daily progress reports for circles.
    Runs daily at configured time (default: 8:00 AM UTC)
    """
    start_time = datetime()
    logging.info(f'Daily Report Generation Started: {start_time.isoformat()}')

    client = None

    try:
        # ========================================
        # 1. SETUP - Connect to Cosmos DB
        # ========================================
        connection_string = os.environ['COSMOS_CONNECTION_STRING']
        client = MongoClient(connection_string)
        logging.info('Connected to Cosmos DB')

        user_db = client['userdb']
        course_db = client['coursedb']
        
        circles_collection = user_db['circles']
        progress_collection = course_db['progress']
        reports_collection = course_db['reports']

        # Create indexes if they don't exist (idempotent operation)
        ensure_indexes(reports_collection)

        # ========================================
        # 2. EXTRACT - Fetch Circles and Progress Data
        # ========================================
        
        # Get all unique circles
        unique_circle_ids = circles_collection.distinct('circleId')
        logging.info(f'Found {len(unique_circle_ids)} circles to process')

        if len(unique_circle_ids) == 0:
            logging.info('No circles found. Exiting.')
            return

        # Define time range (last 24 hours)
        end_time = datetime()
        start_time_24h = end_time - timedelta(hours=24)
        report_date = end_time.strftime('%Y-%m-%d')

        logging.info(f'Report period: {start_time_24h.isoformat()} to {end_time.isoformat()}')

        # ========================================
        # 3. PROCESS - Generate Report for Each Circle
        # ========================================
        
        reports = []
        success_count = 0
        error_count = 0

        for circle in unique_circle_ids:
            try:
                # Get circle info from first membership document
                circle_doc = circles_collection.find_one({'circleId': circle_id})
                circle_name = circle_doc.get('circleName', 'Unknown Circle') if circle_doc else 'Unknown Circle'
                logging.info(f'INFO - Processing circle: {circle_name} ({circle_id})')

                # Query memberships for this circle
                circle_id = str(circle.get('_id'))
                memberships = list(circles_collection.find({
                    'circleId': circle_id,
                    'userRole': 'student'
                }))
                student_ids = [m.get('userId') for m in memberships]

                if len(student_ids) == 0:
                    logging.info(f'Circle {circle_id} has no students. Skipping.')
                    continue

                # Fetch progress data for these students
                progress_query = {
                    'userId': {'$in': student_ids},
                    'submittedAt': {'$gte': start_time_24h, '$lte': end_time}
                }
                progress_data = list(progress_collection.find(progress_query))

                logging.info(f'Found {len(progress_data)} progress entries for circle {circle_id}')

                # ========================================
                # 4. TRANSFORM - Aggregate and Structure Data
                # ========================================
                
                report = generate_report(
                    circle_id,
                    circle_name,
                    len(memberships),  # Total students count
                    progress_data, 
                    report_date, 
                    start_time_24h, 
                    end_time
                )
                reports.append(report)
                success_count += 1

            except Exception as error:
                error_count += 1
                logging.error(f'Error processing circle {circle_id}: {str(error)}')
                # Continue processing other circles

        # ========================================
        # 5. LOAD - Save Reports to Database
        # ========================================
        
        if len(reports) > 0:
            result = reports_collection.insert_many(reports)
            logging.info(f'Successfully saved {len(result.inserted_ids)} reports to database')
        else:
            logging.info('No reports generated')

        # ========================================
        # 6. SUMMARY
        # ========================================
        
        duration = (datetime() - start_time).total_seconds()
        logging.info('========================================')
        logging.info('Daily Report Generation Complete')
        logging.info(f'Total circles processed: {len(circles)}')
        logging.info(f'Reports generated: {success_count}')
        logging.info(f'Errors: {error_count}')
        logging.info(f'Duration: {duration:.2f} seconds')
        logging.info('========================================')

    except Exception as error:
        logging.error(f'Fatal error in report generation: {str(error)}')
        raise  # Re-throw to mark function execution as failed

    finally:
        if client:
            client.close()
            logging.info('Database connection closed')


# ========================================
# HELPER FUNCTIONS
# ========================================

def generate_report(
    circle_id: str,
    circle_name: str,
    total_students: int,
    progress_data: List[Dict[str, Any]], 
    report_date: str,
    start_time: datetime,
    end_time: datetime
) -> Dict[str, Any]:
    """
    Generate report structure with aggregated data
    
    Args:
        circle: Circle document from database
        progress_data: List of progress entries
        report_date: Date string (YYYY-MM-DD)
        start_time: Report period start
        end_time: Report period end
        
    Returns:
        Complete report document ready to be saved
    """
    circle_name = circle.get('circleName', 'Unknown Circle')
    
    # Get unique active students
    active_student_ids = set(p.get('userId') for p in progress_data)
    
    # Calculate summary metrics
    materials_completed = sum(1 for p in progress_data if p.get('isCompleted', False))
    total_time_spent = sum(p.get('timeSpentSeconds', 0) for p in progress_data)
    avg_time_per_student = round(total_time_spent / len(active_student_ids)) if len(active_student_ids) > 0 else 0

    # Group progress by course
    course_groups = {}
    for p in progress_data:
        course_id = p.get('courseId')
        if course_id not in course_groups:
            course_groups[course_id] = {
                'courseId': course_id,
                'activeStudents': set(),
                'materialsCompleted': 0,
                'totalTimeSpent': 0
            }
        course_groups[course_id]['activeStudents'].add(p.get('userId'))
        if p.get('isCompleted', False):
            course_groups[course_id]['materialsCompleted'] += 1
        course_groups[course_id]['totalTimeSpent'] += p.get('timeSpentSeconds', 0)

    progress_by_course_summary = [
        {
            'courseId': g['courseId'],
            'activeStudents': len(g['activeStudents']),
            'materialsCompleted': g['materialsCompleted'],
            'totalTimeSpent': g['totalTimeSpent']
        }
        for g in course_groups.values()
    ]

    # Group progress by student
    student_groups = {}
    for p in progress_data:
        user_id = p.get('userId')
        if user_id not in student_groups:
            student_groups[user_id] = {
                'userId': user_id,
                'progressEntries': 0,
                'materialsCompleted': 0,
                'totalTimeSpent': 0,
                'latestUpdate': None,
                'latestTimestamp': None
            }
        student_groups[user_id]['progressEntries'] += 1
        if p.get('isCompleted', False):
            student_groups[user_id]['materialsCompleted'] += 1
        student_groups[user_id]['totalTimeSpent'] += p.get('timeSpentSeconds', 0)
        
        # Track latest update
        submitted_at = p.get('submittedAt')
        if (not student_groups[user_id]['latestTimestamp'] or 
            submitted_at > student_groups[user_id]['latestTimestamp']):
            student_groups[user_id]['latestUpdate'] = p.get('updateText')
            student_groups[user_id]['latestTimestamp'] = submitted_at

    student_progress_summary = [
        {
            'userId': s['userId'],
            'progressEntries': s['progressEntries'],
            'materialsCompleted': s['materialsCompleted'],
            'totalTimeSpent': s['totalTimeSpent'],
            'latestUpdate': s['latestUpdate']
        }
        for s in student_groups.values()
    ]

    # Get total students in circle (for completion rate calculation)
    members = circle.get('members', [])
    total_students = sum(1 for m in members if m.get('userRole') == 'student')
    completion_rate = round(len(active_student_ids) / total_students, 2) if total_students > 0 else 0

    # Build final report document
    return {
        'reportId': f'{circle_id}_{report_date}',
        'circleId': circle_id,
        'circleName': circle_name,
        'reportDate': report_date,
        'reportPeriod': {
            'startTime': start_time.isoformat(),
            'endTime': end_time.isoformat()
        },
        'generatedAt': datetime().isoformat(),
        'summary': {
            'totalStudents': total_students,
            'activeStudents': len(active_student_ids),
            'totalProgressEntries': len(progress_data),
            'materialsCompleted': materials_completed,
            'totalTimeSpentSeconds': total_time_spent,
            'averageTimePerStudent': avg_time_per_student,
            'completionRate': completion_rate
        },
        'progressByCourse': progress_by_course_summary,
        'studentProgress': student_progress_summary,
        'detailedProgress': progress_data  # Full data for reference
    }


def ensure_indexes(reports_collection) -> None:
    """
    Ensure database indexes exist for efficient querying
    
    Args:
        reports_collection: MongoDB collection object
    """
    try:
        reports_collection.create_index([('circleId', 1), ('reportDate', -1)])
        reports_collection.create_index([('reportDate', -1)])
        logging.info('Database indexes ensured')
    except Exception as error:
        logging.warning(f'Index creation warning: {str(error)}')
        # Non-fatal - continue execution