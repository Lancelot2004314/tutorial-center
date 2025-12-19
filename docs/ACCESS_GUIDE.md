# Tutorial Center System - Access Guide

## Quick Access Options

### Option 1: Same WiFi Network (Local Access)
If you're on the same WiFi network as the server:

1. **Start the server:**
   ```bash
   ./start_server_local.sh
   ```

2. **Access the system:**
   - The script will show you the local IP address
   - Use: `http://[LOCAL_IP]:5001`
   - Example: `http://192.168.1.100:5001`

### Option 2: Different WiFi Network (External Access)
If you're on a different network or want to access from anywhere:

1. **Start the server with external access:**
   ```bash
   ./start_server_external.sh
   ```

2. **Access the system:**
   - The script will generate a public URL
   - Use the provided public URL (e.g., `https://abc123.ngrok.io`)
   - The URL will be saved to `external_url.txt` for easy reference

## System Features

### Available Pages:
- **Dashboard:** `/` - Main system overview
- **Teachers:** `/teachers` - Manage teachers
- **Students:** `/students` - Manage students  
- **Classrooms:** `/classrooms` - Manage classrooms
- **Schedules:** `/schedules` - View and manage schedules
- **Analytics:** `/schedule-analytics` - Schedule analysis dashboard
- **Weekly Scheduler:** `/weekly-scheduler` - Advanced scheduling tools

### Default Login (if enabled):
- Username: `admin`
- Password: `admin123`

## Troubleshooting

### If local access doesn't work:
1. Check if you're on the same WiFi network
2. Ensure the server is running (`./start_server_local.sh`)
3. Try accessing `http://localhost:5001` on the server machine first

### If external access doesn't work:
1. Check if ngrok is installed: `which ngrok`
2. Install ngrok if needed: `brew install ngrok/ngrok/ngrok`
3. Check the `ngrok.log` file for errors
4. Ensure port 5001 is not blocked by firewall

### Common Issues:
- **Port already in use:** The scripts will automatically kill existing processes
- **Permission denied:** Run `chmod +x *.sh` to make scripts executable
- **Virtual environment:** Ensure you're in the project directory with `venv/` folder

## Security Notes

- **Local access:** Only works on the same WiFi network
- **External access:** Creates a public URL that anyone can access
- **Development mode:** CSRF protection is disabled for easier testing
- **Production:** Always enable proper security settings before deployment

## Support

If you encounter issues:
1. Check the terminal output for error messages
2. Look at `flask_app.log` for detailed logs
3. Ensure all dependencies are installed: `pip install -r requirements.txt` 