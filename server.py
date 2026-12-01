import socket
import threading
import database

HOST = "127.0.0.1"
PORT = 65432


def handle_client(conn, addr):
    """
    Runs in its own thread for each connected client.
    Receives a command, calls the right DB function, sends response back.
    """
    print(f"[CONNECTED] {addr}")
    try:
        while True:
            data = conn.recv(1024).decode("utf-8").strip()
            if not data or data == "EXIT":
                break

            parts = data.split("|")
            command = parts[0].upper()

            try:
                if command == "ADD" and len(parts) == 5:
                    response = database.add_student(parts[1], parts[2], parts[3], parts[4])
                elif command == "VIEW_ALL":
                    response = database.view_all()
                elif command == "SEARCH" and len(parts) == 2:
                    response = database.search_student(parts[1])
                elif command == "UPDATE_GRADE" and len(parts) == 4:
                    response = database.update_grade(parts[1], parts[2], float(parts[3]))
                elif command == "DELETE" and len(parts) == 2:
                    response = database.delete_student(parts[1])
                elif command == "VIEW_GRADES" and len(parts) == 2:
                    response = database.view_grades(parts[1])
                else:
                    response = "ERROR: Unknown command."
            except ValueError:
                # Bad year / marks (not a number) -> reply instead of crashing the thread
                response = "ERROR: Year and marks must be numbers."
            except Exception as e:
                response = f"ERROR: Server problem ({e})."

            conn.sendall((response + "\n").encode("utf-8"))

    except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
        pass
    finally:
        conn.close()
        print(f"[DISCONNECTED] {addr}")


def start_server():
    database.init_db()
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen()
    print(f"[SERVER STARTED] Listening on {HOST}:{PORT}")

    try:
        while True:
            conn, addr = server.accept()
            thread = threading.Thread(target=handle_client, args=(conn, addr))
            thread.daemon = True
            thread.start()
            print(f"[ACTIVE CONNECTIONS] {threading.active_count() - 1}")
    except KeyboardInterrupt:
        print("\n[SERVER STOPPED]")
    finally:
        server.close()


if __name__ == "__main__":
    start_server()
