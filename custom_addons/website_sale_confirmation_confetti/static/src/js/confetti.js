/**
 * Party popper confetti over the whole page, drawn on a canvas: two poppers in the bottom
 * corners shoot paper pieces and curly streamers up into the page, smaller pops burst here and
 * there, then everything flutters down and the canvas is removed.
 */

const FRAME = 1000 / 60; // The speeds below are in pixels per frame at 60 frames per second
const GRAVITY = 0.12;
const DRAG = 0.97; // Part of its speed a piece keeps from one frame to the next
const MAX_DURATION = 9000;
const FADE_DURATION = 800;
const GOLD = [255, 197, 61];

// Pops after the corner poppers: [delay in ms, x, y in parts of the page]
const POPS = [
    [300, 0.25, 0.3],
    [550, 0.75, 0.25],
    [800, 0.5, 0.15],
];

const random = (min, max) => min + Math.random() * (max - min);
const clamp = (value, min, max) => Math.min(Math.max(value, min), max);
const css = ([r, g, b]) => `rgb(${r}, ${g}, ${b})`;
const mix = (color, other, ratio) => color.map((value, i) => Math.round(value + (other[i] - value) * ratio));

/**
 * Colors of the confetti: each given color and a light tint of it, plus gold.
 *
 * @param {string[]} colors any CSS colors; invalid or empty ones are skipped
 * @returns {number[][]} [r, g, b] colors
 */
export function makePalette(colors) {
    const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
    const palette = [];
    for (const color of colors) {
        if (!color || !CSS.supports('color', color)) {
            continue;
        }
        ctx.clearRect(0, 0, 1, 1);
        ctx.fillStyle = color;
        ctx.fillRect(0, 0, 1, 1);
        const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
        palette.push([r, g, b], mix([r, g, b], [255, 255, 255], 0.4));
    }
    palette.push(GOLD, mix(GOLD, [255, 255, 255], 0.45));
    return palette;
}

class Piece {
    constructor({ x, y, vx, vy, color, scale }) {
        Object.assign(this, { x, y, vx, vy });
        const shape = Math.random();
        this.shape = shape < 0.55 ? 'paper' : shape < 0.75 ? 'dot' : 'streamer';
        this.width = random(5, 9) * scale;
        this.height = this.width * random(1.4, 2);
        this.radius = random(2.5, 4.5) * scale;
        this.length = random(22, 36) * scale;
        this.waves = random(1.2, 2);
        this.rotation = random(0, 2 * Math.PI);
        this.spin = random(-0.15, 0.15);
        // Turning over on itself: drawn squeezed, darker when its back is shown
        this.tilt = random(0, 2 * Math.PI);
        this.tiltSpeed = random(0.08, 0.2);
        // Side to side swaying while falling
        this.sway = random(0, 2 * Math.PI);
        this.swaySpeed = random(0.05, 0.11);
        this.swayWidth = random(0.6, 1.8) * scale;
        // Streamers float a little longer than paper
        this.drag = this.shape === 'streamer' ? DRAG - 0.012 : DRAG - random(0, 0.012);
        this.front = css(color);
        this.back = css(mix(color, [0, 0, 0], 0.25));
    }

    update(frames) {
        const drag = this.drag ** frames;
        this.vx *= drag;
        this.vy = this.vy * drag + GRAVITY * frames;
        this.sway += this.swaySpeed * frames;
        const sway = this.vy > 0 ? Math.sin(this.sway) * this.swayWidth : 0;
        this.x += (this.vx + sway) * frames;
        this.y += this.vy * frames;
        this.rotation += this.spin * frames;
        this.tilt += this.tiltSpeed * frames;
    }

    draw(ctx) {
        const turn = Math.cos(this.tilt);
        ctx.save();
        ctx.translate(this.x, this.y);
        ctx.rotate(this.rotation);
        ctx.scale(1, Math.max(Math.abs(turn), 0.08));
        ctx.fillStyle = ctx.strokeStyle = turn >= 0 ? this.front : this.back;
        if (this.shape === 'paper') {
            ctx.fillRect(-this.width / 2, -this.height / 2, this.width, this.height);
        } else if (this.shape === 'dot') {
            ctx.beginPath();
            ctx.arc(0, 0, this.radius, 0, 2 * Math.PI);
            ctx.fill();
        } else {
            ctx.lineWidth = this.width * 0.35;
            ctx.lineCap = 'round';
            ctx.beginPath();
            for (let step = 0; step <= 12; step++) {
                const x = this.length * (step / 12 - 0.5);
                const y = Math.sin((step / 12) * this.waves * 2 * Math.PI) * this.width * 0.5;
                step ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
            }
            ctx.stroke();
        }
        ctx.restore();
    }
}

/**
 * Launches the confetti.
 *
 * @param {Object} [options]
 * @param {number[][]} [options.palette] [r, g, b] colors, see `makePalette`
 * @returns {{ stop: Function, finished: Promise }} `stop` removes it at once, `finished`
 *     resolves once the canvas is removed
 */
export function launchConfetti({ palette = makePalette([]) } = {}) {
    const canvas = document.createElement('canvas');
    canvas.className = 'o_wsale_confetti';
    canvas.setAttribute('aria-hidden', 'true');
    document.body.append(canvas);
    const ctx = canvas.getContext('2d');

    let width, height;
    const resize = () => {
        const ratio = window.devicePixelRatio || 1;
        // The window without its scrollbar, as set in the CSS
        width = canvas.clientWidth;
        height = canvas.clientHeight;
        canvas.width = Math.round(width * ratio);
        canvas.height = Math.round(height * ratio);
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    };
    resize();
    window.addEventListener('resize', resize);

    // Fewer, smaller pieces on a phone than on a large screen
    const amount = clamp((width * height) / (1400 * 900), 0.45, 1.3);
    const scale = clamp(Math.min(width, height) / 800, 0.75, 1.2);
    const color = () => palette[Math.floor(Math.random() * palette.length)];
    const pieces = [];

    const shootPopper = (side) => {
        for (let i = 0; i < Math.round(90 * amount); i++) {
            // Aimed at a point of the page: up to its top, towards its middle
            const reach = width * (0.05 + Math.random() ** 1.3 * 0.6);
            const rise = height * random(0.5, 1);
            pieces.push(new Piece({
                x: side === 'left' ? random(-10, 10) : width + random(-10, 10),
                y: height + random(0, 10),
                vx: (side === 'left' ? 1 : -1) * reach / 32 * random(0.9, 1.1),
                vy: -rise / 24 * random(0.9, 1.1),
                color: color(),
                scale,
            }));
        }
    };
    const pop = (x, y) => {
        for (let i = 0; i < Math.round(50 * amount); i++) {
            const angle = random(0, 2 * Math.PI);
            const speed = random(2, 9) * scale;
            // Not all from the same point: no clump at the start
            const spread = random(0, 14) * scale;
            pieces.push(new Piece({
                x: x * width + Math.cos(angle) * spread,
                y: y * height + Math.sin(angle) * spread,
                vx: Math.cos(angle) * speed,
                vy: Math.sin(angle) * speed - 2 * scale,
                color: color(),
                scale,
            }));
        }
    };

    let frameId;
    let resolveFinished;
    const finished = new Promise((resolve) => (resolveFinished = resolve));
    const stop = () => {
        cancelAnimationFrame(frameId);
        window.removeEventListener('resize', resize);
        canvas.remove();
        resolveFinished();
    };

    shootPopper('left');
    shootPopper('right');
    const pops = [...POPS];
    // Time of the animation, not of the clock: it doesn't run while the page is hidden
    let elapsed = 0;
    let lastTime;
    const frame = (time) => {
        // At most 3 frames at once, e.g. after the page was hidden
        const frames = lastTime === undefined ? 1 : Math.min((time - lastTime) / FRAME, 3);
        lastTime = time;
        elapsed += frames * FRAME;
        while (pops.length && pops[0][0] <= elapsed) {
            const [, x, y] = pops.shift();
            pop(x, y);
        }
        ctx.clearRect(0, 0, width, height);
        ctx.globalAlpha = clamp((MAX_DURATION - elapsed) / FADE_DURATION, 0, 1);
        let visible = 0;
        for (const piece of pieces) {
            piece.update(frames);
            if (piece.y < height + 40 && piece.x > -60 && piece.x < width + 60) {
                piece.draw(ctx);
                visible++;
            }
        }
        if ((visible || pops.length) && elapsed < MAX_DURATION) {
            frameId = requestAnimationFrame(frame);
        } else {
            stop();
        }
    };
    frameId = requestAnimationFrame(frame);
    return { stop, finished };
}
