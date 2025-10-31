#!/usr/bin/env python3
"""
Simple script to run the Auction House application
"""

from app import app

if __name__ == '__main__':
    print("🔨 Starting Auction House...")
    print("🌐 Open your browser to: http://127.0.0.1:5000")
    print("🛑 Press Ctrl+C to stop the server")
    print("-" * 50)
    
    app.run(debug=True, host='127.0.0.1', port=5000)