import socket

HOST = "127.0.0.1"
PORT = 65432


def send_command(sock, command):
    sock.sendall((command + "\n").encode("utf-8"))
    response = ""
    while True:
        chunk = sock.recv(4096).decode("utf-8")
        if not chunk:
            # Server closed the connection -> stop instead of looping forever
            raise ConnectionError("Server closed the connection.")
        response += chunk
        if response.endswith("\n"):
            break
    return response.strip()


def menu():
    print("\n===== Student Record Management System =====")
    print("1. Add Student")
    print("2. View All Students")
    print("3. Search Student")
    print("4. Update / Add Grade")
    print("5. View Grades")
    print("6. Delete Student")
    print("0. Exit")
    return input("Choose: ").strip()


def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.connect((HOST, PORT))
    except ConnectionRefusedError:
        print(f"Could not connect to {HOST}:{PORT}. Is server.py running?")
        return
    print(f"Connected to server at {HOST}:{PORT}")

    try:
        while True:
            choice = menu()

            if choice == "1":
                name = input("Name: ")
                roll = input("Roll: ")
                dept = input("Dept: ")
                year = input("Year: ")
                print(send_command(sock, f"ADD|{name}|{roll}|{dept}|{year}"))

            elif choice == "2":
                print(send_command(sock, "VIEW_ALL"))

            elif choice == "3":
                roll = input("Roll: ")
                print(send_command(sock, f"SEARCH|{roll}"))

            elif choice == "4":
                roll    = input("Roll: ")
                subject = input("Subject: ")
                marks   = input("Marks: ")
                print(send_command(sock, f"UPDATE_GRADE|{roll}|{subject}|{marks}"))

            elif choice == "5":
                roll = input("Roll: ")
                print(send_command(sock, f"VIEW_GRADES|{roll}"))

            elif choice == "6":
                roll = input("Roll: ")
                confirm = input(f"Delete student with roll {roll}? (yes/no): ")
                if confirm.lower() == "yes":
                    print(send_command(sock, f"DELETE|{roll}"))

            elif choice == "0":
                # Server does not reply to EXIT, so just send it and leave
                sock.sendall(b"EXIT\n")
                break

            else:
                print("Invalid choice.")

    except ConnectionError as e:
        print(f"Connection lost: {e}")
    except KeyboardInterrupt:
        print("\nInterrupted.")
    finally:
        sock.close()
        print("Disconnected.")


if __name__ == "__main__":
    main()
