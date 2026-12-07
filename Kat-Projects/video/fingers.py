"""number.py: count the fingers (0-5) you hold up inside the box on screen.

    python number.py collect 3     # save pictures of a hand showing 3 fingers (do 0..5)
    python number.py train         # train the network on the pictures
    python number.py run           # live camera: shows the number it sees

The camera view is shown in a web browser: open http://sally.local:8000
"""
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

DATA = Path(__file__).parent / "data_hands"  # data_hands/0 ... data_hands/5
MODEL_FILE = Path(__file__).parent / "number.pt"
SIZE = 64  # the network sees a 64 x 64 grayscale picture
BOX = 0.7  # the box is 70% of the frame height, centered
PORT = 8000  # web page port for the camera view


# ---------------------------------------------------------------- camera

def get_box(frame):
    h, w = frame.shape[:2]
    side = int(h * BOX)
    x, y = (w - side) // 2, (h - side) // 2
    return x, y, side


def crop(frame):
    """Cut out the box, make it gray, shrink it to 64 x 64."""
    x, y, side = get_box(frame)
    gray = cv2.cvtColor(frame[y:y + side, x:x + side], cv2.COLOR_BGR2GRAY)
    return cv2.resize(gray, (SIZE, SIZE))


def draw(frame, text):
    x, y, side = get_box(frame)
    cv2.rectangle(frame, (x, y), (x + side, y + side), (0, 255, 0), 2)
    cv2.putText(frame, text, (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 255), 3)


# ---------------------------------------------------------------- web view
# The board has no screen, so instead of cv2.imshow we send the pictures to a web page.

latest_jpg = None  # the newest picture as a JPEG, read by the web page


class Stream(BaseHTTPRequestHandler):
    def do_GET(self):
        # "multipart/x-mixed-replace" lets the browser show one JPEG after another as a video
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.end_headers()
        try:
            while True:
                if latest_jpg is not None:
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + latest_jpg + b"\r\n")
                time.sleep(0.05)  # about 20 pictures per second
        except (BrokenPipeError, ConnectionResetError):
            pass  # the browser tab was closed

    def log_message(self, *args):
        pass  # don't print a line for every request


def start_web_view():
    server = ThreadingHTTPServer(("", PORT), Stream)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Camera view: http://sally.local:{PORT}")


def show(frame):
    global latest_jpg
    latest_jpg = cv2.imencode(".jpg", frame)[1].tobytes()


def open_camera():
    cam = cv2.VideoCapture(0)
    if not cam.isOpened():
        sys.exit("Could not open the camera. Is it plugged in?")
    start_web_view()
    return cam


# ---------------------------------------------------------------- the network

class Net(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv1 = nn.Conv2d(1, 8, kernel_size=3, padding=1)    # 1 x 64 x 64 -> 8 x 64 x 64
        self.conv2 = nn.Conv2d(8, 16, kernel_size=3, padding=1)   # 8 x 32 x 32 -> 16 x 32 x 32
        self.conv3 = nn.Conv2d(16, 32, kernel_size=3, padding=1)  # 16 x 16 x 16 -> 32 x 16 x 16
        self.pool = nn.MaxPool2d(2)                               # halves width and height
        self.fc = nn.Linear(32 * 8 * 8, 6)                        # 6 scores: one per number 0..5

    def forward(self, x):
        x = self.pool(F.relu(self.conv1(x)))  # -> 8 x 32 x 32
        x = self.pool(F.relu(self.conv2(x)))  # -> 16 x 16 x 16
        x = self.pool(F.relu(self.conv3(x)))  # -> 32 x 8 x 8
        return self.fc(x.flatten(1))          # -> 6 scores


def to_tensor(gray_images):
    """list of 64 x 64 images (0..255) -> tensor of shape (N, 1, 64, 64) with values 0..1"""
    return torch.tensor(np.array(gray_images), dtype=torch.float32).unsqueeze(1) / 255


# ---------------------------------------------------------------- collect

def collect(digit):
    folder = DATA / digit
    folder.mkdir(parents=True, exist_ok=True)
    cam = open_camera()
    state = {"saving": False, "quit": False}

    def keys():
        """Read the terminal: ENTER = start/stop saving, q + ENTER = quit."""
        while not state["quit"]:
            if input().strip() == "q":
                state["quit"] = True
            else:
                state["saving"] = not state["saving"]

    threading.Thread(target=keys, daemon=True).start()
    last = 0.0
    print(f"Show {digit} fingers in the box. ENTER = start/stop saving, q + ENTER = quit.")
    while not state["quit"]:
        ok, frame = cam.read()
        if not ok:
            continue
        if state["saving"] and time.time() - last > 0.2:  # one picture every 0.2 s
            cv2.imwrite(str(folder / f"{int(time.time() * 1000)}.jpg"), crop(frame))
            last = time.time()
        count = len(list(folder.glob("*.jpg")))
        draw(frame, f"{digit} fingers: {count} saved" + ("  SAVING" if state["saving"] else ""))
        show(frame)


# ---------------------------------------------------------------- train

def augment(x):
    """Make each training picture a little different: random brightness and a small shift."""
    x = x * (0.8 + 0.4 * torch.rand(len(x), 1, 1, 1))
    dx, dy = torch.randint(-4, 5, (2,)).tolist()
    return torch.roll(x, (dy, dx), (2, 3)).clamp(0, 1)


def train():
    # Load the pictures. The newest 20% of each number is kept aside as the test set
    # (pictures taken one after another look alike, so we test on the newest ones).
    x_train, y_train, x_test, y_test = [], [], [], []
    for digit in range(6):
        files = sorted((DATA / str(digit)).glob("*.jpg"))
        if len(files) < 10:
            sys.exit(f"Need at least 10 pictures of {digit} (found {len(files)}). Run: collect {digit}")
        split = int(len(files) * 0.8)
        for i, f in enumerate(files):
            image = cv2.imread(str(f), cv2.IMREAD_GRAYSCALE)
            if i < split:
                x_train.append(image)
                y_train.append(digit)
            else:
                x_test.append(image)
                y_test.append(digit)
    x_train, x_test = to_tensor(x_train), to_tensor(x_test)
    y_train, y_test = torch.tensor(y_train), torch.tensor(y_test)
    print(f"{len(x_train)} training pictures, {len(x_test)} test pictures")

    model = Net()
    loss_fn = nn.CrossEntropyLoss()
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)

    for epoch in range(30):
        model.train()
        order = torch.randperm(len(x_train))  # shuffle
        for i in range(0, len(order), 16):    # 16 pictures at a time
            batch = order[i:i + 16]
            loss = loss_fn(model(augment(x_train[batch])), y_train[batch])
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            accuracy = (model(x_test).argmax(1) == y_test).float().mean()
        print(f"epoch {epoch + 1:2d}  last loss {loss.item():.3f}  test accuracy {accuracy:.0%}")

    # Which numbers get mixed up? Row = true number, column = what the network said.
    with torch.no_grad():
        guesses = model(x_test).argmax(1)
    table = np.zeros((6, 6), dtype=int)
    for truth, guess in zip(y_test, guesses):
        table[truth, guess] += 1
    print("rows = true number, columns = guess:")
    print(table)
    torch.save(model.state_dict(), MODEL_FILE)
    print("saved", MODEL_FILE)


# ---------------------------------------------------------------- run

def run():
    model = Net()
    model.load_state_dict(torch.load(MODEL_FILE))
    model.eval()
    cam = open_camera()
    print("Ctrl+C = quit")
    while True:
        ok, frame = cam.read()
        if not ok:
            continue
        with torch.no_grad():
            scores = model(to_tensor([crop(frame)]))
        number = scores.argmax(1).item()
        confidence = F.softmax(scores, 1).max().item()
        draw(frame, f"{number}   ({confidence:.0%} sure)")
        show(frame)


if len(sys.argv) >= 2 and sys.argv[1] == "collect" and len(sys.argv) == 3:
    collect(sys.argv[2])
elif len(sys.argv) == 2 and sys.argv[1] == "train":
    train()
elif len(sys.argv) == 2 and sys.argv[1] == "run":
    run()
else:
    print(__doc__)
