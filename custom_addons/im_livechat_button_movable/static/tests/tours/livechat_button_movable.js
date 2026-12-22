import { registry } from "@web/core/registry";

const ROOT = ".o-livechat-root:shadow";
const POSITION_KEY = "im_livechat_button_movable.position";
const TEXT_HIDDEN_KEY = "im_livechat_button_movable.text_hidden";

const shadow = () => document.querySelector(".o-livechat-root").shadowRoot;
const hubRect = () => shadow().querySelector(".o-mail-ChatHub-bubbles").getBoundingClientRect();

function check(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

/** A finger event, as a phone sends them (pointerType "touch"). */
function touch(type, x, y) {
    const button = shadow().querySelector(".o-livechat-LivechatButton");
    button.dispatchEvent(
        new PointerEvent(type, {
            pointerId: 7,
            pointerType: "touch",
            isPrimary: true,
            clientX: x,
            clientY: y,
            bubbles: true,
            composed: true,
            cancelable: true,
        })
    );
}

registry.category("web_tour.tours").add("im_livechat_button_movable", {
    steps: () => [
        {
            content: "Clean start",
            trigger: "body",
            run() {
                localStorage.removeItem(POSITION_KEY);
                sessionStorage.removeItem(TEXT_HIDDEN_KEY);
            },
        },
        {
            content: "The notification text has a close button",
            trigger: `${ROOT} .o-livechat-LivechatButton-notification:contains(Need help?) .o-livechat-LivechatButton-notificationClose`,
            run: "click",
        },
        {
            content: "Closing it hides the text, without opening the chat",
            trigger: `${ROOT} .o-livechat-LivechatButton:not(:has(.o-livechat-LivechatButton-notification))`,
            run() {
                check(sessionStorage.getItem(TEXT_HIDDEN_KEY) === "1", "hidden for the session");
                check(!shadow().querySelector(".o-mail-ChatWindow"), "chat opened");
                const start = hubRect();
                window.movableStart = { left: start.left, top: start.top };
            },
        },
        {
            content: "Slide a finger on the button: it moves at once (no long press)",
            trigger: `${ROOT} .o-livechat-LivechatButton`,
            run() {
                const button = shadow()
                    .querySelector(".o-livechat-LivechatButton")
                    .getBoundingClientRect();
                const x = button.left + button.width / 2;
                const y = button.top + button.height / 2;
                touch("pointerdown", x, y);
                for (let i = 1; i <= 10; i++) {
                    touch("pointermove", x + ((60 - x) * i) / 10, y + ((250 - y) * i) / 10);
                }
                touch("pointerup", 60, 250);
            },
        },
        {
            content: "The button followed the finger to the left half, and its place is saved",
            trigger: `${ROOT} .o-mail-ChatHub-bubbles.o-livechat-atLeft`,
            run() {
                const rect = hubRect();
                check(rect.left < window.movableStart.left - 100, `left ${rect.left}`);
                check(rect.top < window.movableStart.top - 100, `top ${rect.top}`);
                check(!shadow().querySelector(".o-mail-ChatWindow"), "the drag opened the chat");
                check(!shadow().querySelector(".o-mail-ChatHub-optionsBtn"), "the ... menu shows");
                const saved = JSON.parse(localStorage.getItem(POSITION_KEY));
                check(saved.x < 0.5 && saved.y < 0.5, `saved ${localStorage.getItem(POSITION_KEY)}`);
                window.sessionStorage.setItem("movableDropped", JSON.stringify([rect.left, rect.top]));
            },
        },
        {
            content: "Reload the page",
            trigger: "body",
            run() {
                window.location.reload();
            },
            expectUnloadPage: true,
        },
        {
            content: "The button is back where it was left, the text still hidden",
            trigger: `${ROOT} .o-mail-ChatHub-bubbles.o-livechat-atLeft .o-livechat-LivechatButton`,
            run() {
                const [left, top] = JSON.parse(sessionStorage.getItem("movableDropped"));
                const rect = hubRect();
                check(Math.abs(rect.left - left) <= 1 && Math.abs(rect.top - top) <= 1,
                    `at ${rect.left},${rect.top} instead of ${left},${top}`);
                check(!shadow().querySelector(".o-livechat-LivechatButton-notification"),
                    "the text is back");
            },
        },
        {
            content: "A tap still opens the chat",
            trigger: `${ROOT} .o-livechat-LivechatButton`,
            run: "click",
        },
        {
            trigger: `${ROOT} .o-mail-ChatWindow`,
        },
    ],
});
