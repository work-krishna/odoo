import { ChatHub } from "@mail/core/common/chat_hub";
import { useEffect, useExternalListener } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { patch } from "@web/core/utils/patch";

/** localStorage key of the place the visitor moved the chat button to. */
export const POSITION_KEY = "im_livechat_button_movable.position";
/** Bus event telling the button it has been moved. */
export const MOVED_EVENT = "im_livechat_button_movable:moved";
/** How far (px) a finger travels on the button before it moves it: less is a tap. */
const TOUCH_SLOP = 8;
/** What a finger drags the bubbles by: the live chat button and folded chats. */
const HANDLE_SELECTOR = ".o-livechat-LivechatButton, .o-mail-ChatBubble";
/** Inside a handle, but not one. */
const IGNORE_SELECTOR = ".o-livechat-LivechatButton-notificationClose";

const clamp = (value, min, max) => Math.min(Math.max(value, min), max);

function viewportSize() {
    const { clientWidth, clientHeight } = document.documentElement;
    return { width: clientWidth, height: clientHeight };
}

/**
 * The saved place: how far along the free space on the left (x) and above (y) the
 * bubbles are, from 0 to 1. A share rather than pixels, so the bubbles stay on
 * screen after a rotation or resize.
 *
 * @returns {{ x: number, y: number } | null}
 */
export function readSavedPosition() {
    try {
        const saved = JSON.parse(browser.localStorage.getItem(POSITION_KEY));
        if (Number.isFinite(saved?.x) && Number.isFinite(saved?.y)) {
            return { x: clamp(saved.x, 0, 1), y: clamp(saved.y, 0, 1) };
        }
    } catch {
        // Not JSON: as if nothing was saved.
    }
    return null;
}

patch(ChatHub.prototype, {
    setup() {
        super.setup(...arguments);
        this.savedPosition = readSavedPosition();
        /** The finger drag in progress, if any. */
        this.touchDrag = null;
        const onPointerDown = (ev) => this.onTouchDragStart(ev);
        useEffect(
            (el) => {
                if (!el) {
                    return;
                }
                // Capturing, so it runs before core's useMovable listener (bubbling, on this
                // same element), which only starts a touch drag after a 300 ms long press.
                el.addEventListener("pointerdown", onPointerDown, { capture: true });
                // The button appears once live chat is available, after the hub is mounted.
                const observer = new ResizeObserver(() => this.applySavedPosition());
                observer.observe(el);
                return () => {
                    el.removeEventListener("pointerdown", onPointerDown, { capture: true });
                    observer.disconnect();
                    this.touchDrag?.cleanup();
                };
            },
            () => [this.ref.el]
        );
        useExternalListener(browser, "resize", () => this.applySavedPosition());
        // Opening a chat window puts the bubbles back in their corner (core); they return
        // to their place once no window is open.
        useEffect(
            (openedCount) => {
                if (!openedCount) {
                    this.applySavedPosition();
                }
            },
            () => [this.chatHub.opened.length]
        );
        useEffect(
            () => this.updateSide(),
            () => [this.position.left, this.position.dragged]
        );
    },

    /** Whether the bubbles can move now: core's condition for dragging them. */
    get canMoveBubbles() {
        return this.chatHub.compact || !this.chatHub.opened.length;
    },

    /** Puts the bubbles where the visitor left them, if they did. */
    applySavedPosition() {
        const el = this.ref.el;
        if (
            !el ||
            !this.savedPosition ||
            this.touchDrag ||
            this.position.isDragging ||
            !this.canMoveBubbles
        ) {
            return;
        }
        const rect = el.getBoundingClientRect();
        if (!rect.width || !rect.height) {
            return; // Nothing shown yet.
        }
        const viewport = viewportSize();
        this.moveBubblesTo(
            this.savedPosition.x * Math.max(viewport.width - rect.width, 0),
            this.savedPosition.y * Math.max(viewport.height - rect.height, 0)
        );
    },

    /**
     * @param {number} left
     * @param {number} top
     */
    moveBubblesTo(left, top) {
        const position = {
            dragged: true,
            top: `${Math.round(top)}px`,
            left: `${Math.round(left)}px`,
            right: "auto",
            // Into `bottom: calc(var(--mail-ChatHub-bubbles-bottom) + ...)`: an invalid
            // calc(), so `bottom` falls back to auto and only `top` places the bubbles.
            bottom: "auto",
        };
        // Also on the element right away: the state only renders on the next frame, and
        // the ResizeObserver calls this just before a paint (no flash in the corner).
        const style = this.ref.el.style;
        style.top = position.top;
        style.left = position.left;
        style.right = position.right;
        style.setProperty("--mail-ChatHub-bubbles-bottom", position.bottom);
        if (Object.entries(position).some(([key, value]) => this.position[key] !== value)) {
            Object.assign(this.position, position);
        }
    },

    /**
     * Saves where the bubbles are, given their top left corner.
     *
     * @param {number} left
     * @param {number} top
     */
    savePosition(left, top) {
        const { width, height } = this.ref.el.getBoundingClientRect();
        const viewport = viewportSize();
        const freeX = viewport.width - width;
        const freeY = viewport.height - height;
        this.savedPosition = {
            x: freeX > 0 ? clamp(left / freeX, 0, 1) : 0,
            y: freeY > 0 ? clamp(top / freeY, 0, 1) : 0,
        };
        browser.localStorage.setItem(POSITION_KEY, JSON.stringify(this.savedPosition));
        this.env.bus.trigger(MOVED_EVENT);
    },

    /** The notification text opens on the side with room: right of the button on the left. */
    updateSide() {
        const el = this.ref.el;
        if (!el) {
            return;
        }
        const rect = el.getBoundingClientRect();
        const atLeft =
            Boolean(this.position.dragged) &&
            rect.left + rect.width / 2 < viewportSize().width / 2;
        el.classList.toggle("o-livechat-atLeft", atLeft);
    },

    /** Mouse drags are core's (useMovable); its drop now also saves the place. */
    onDrop({ top, left }) {
        super.onDrop(...arguments);
        this.savePosition(left, top);
    },

    /**
     * A finger on the button: moves the bubbles as soon as it slides, instead of after
     * core's long press. A tap still reaches the button.
     *
     * @param {PointerEvent} ev
     */
    onTouchDragStart(ev) {
        if (ev.pointerType !== "touch" || !ev.isPrimary || !this.canMoveBubbles) {
            return;
        }
        if (!ev.target.closest(HANDLE_SELECTOR) || ev.target.closest(IGNORE_SELECTOR)) {
            return;
        }
        ev.stopPropagation();
        this.touchDrag?.cleanup();
        const el = this.ref.el;
        const rect = el.getBoundingClientRect();
        const drag = {
            pointerId: ev.pointerId,
            startX: ev.clientX,
            startY: ev.clientY,
            moved: false,
        };
        const onMove = (moveEv) => {
            if (moveEv.pointerId !== drag.pointerId) {
                return;
            }
            const dx = moveEv.clientX - drag.startX;
            const dy = moveEv.clientY - drag.startY;
            if (!drag.moved) {
                if (Math.hypot(dx, dy) < TOUCH_SLOP) {
                    return;
                }
                drag.moved = true;
                el.classList.add("o-livechat-isDragging");
            }
            moveEv.preventDefault();
            const viewport = viewportSize();
            this.moveBubblesTo(
                clamp(rect.left + dx, 0, Math.max(viewport.width - rect.width, 0)),
                clamp(rect.top + dy, 0, Math.max(viewport.height - rect.height, 0))
            );
        };
        const onEnd = (endEv) => {
            if (endEv.pointerId !== drag.pointerId) {
                return;
            }
            drag.cleanup();
            if (!drag.moved) {
                return; // A tap: the click that follows opens the chat.
            }
            const { left, top } = el.getBoundingClientRect();
            this.savePosition(left, top);
            // The lifted finger mustn't also open the chat.
            const preventClick = (clickEv) => {
                clickEv.stopPropagation();
                clickEv.preventDefault();
            };
            el.addEventListener("click", preventClick, { capture: true, once: true });
            browser.setTimeout(
                () => el.removeEventListener("click", preventClick, { capture: true }),
                500
            );
        };
        drag.cleanup = () => {
            browser.removeEventListener("pointermove", onMove);
            browser.removeEventListener("pointerup", onEnd);
            browser.removeEventListener("pointercancel", onEnd);
            el.classList.remove("o-livechat-isDragging");
            if (this.touchDrag === drag) {
                this.touchDrag = null;
            }
        };
        browser.addEventListener("pointermove", onMove, { passive: false });
        browser.addEventListener("pointerup", onEnd);
        browser.addEventListener("pointercancel", onEnd);
        this.touchDrag = drag;
    },
});
