/*
 * votec.c — a C stand-in for the pressure controller of a reactor vessel.
 *
 * There is no hardware in this sample. This program plays the controller,
 * the feed valve and three pressure transmitters on one vessel. One
 * transmitter cannot tell a high pressure from its own fault, and an
 * average lets one bad transmitter drag the answer. So the controller
 * itself lets the three vote. The middle reading is the one used. A
 * transmitter more than 0.5 bar from it for three reports in a row is
 * voted out, and stays out until a person returns it — which is refused
 * while it still disagrees. With two left the higher reading is used, and
 * if those two disagree nothing can be trusted: the feed is closed. The
 * feed is also closed at 8.0 bar. A closed feed opens only by a reset,
 * refused while the cause is still there. "drift" and "pressure" stand in
 * for the transmitters and the vessel. Pressures are in tenths of a bar.
 * It reports every 0.3 s.
 *
 *   in:  drift <a|b|c> <tenths> | pressure <tenths> | return <a|b|c> | reset
 *   out: {"event":"transmitter C voted out · it read 7.2 bar where the middle reading was 6.0 bar"}
 *        {"r":[60,60,72],"out":[0,0,1],"used":60,"feed":1}
 *
 * Build: cc -O2 -o votec votec.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>

#define APART 5
#define HIGH 80
#define REPORTS 3

static int pressure = 60, drift[3], out[3], away[3], feed = 1;
static int r[3], used, split;

/* Works out the readings, the value used and whether the two left disagree. */
static void judge(void) {
    int in[3], n = 0;
    for (int i = 0; i < 3; i++) {
        r[i] = pressure + drift[i];
        if (!out[i]) in[n++] = i;
    }
    split = 0;
    if (n == 3) {
        int a = r[0], b = r[1], c = r[2];
        used = a > b ? (b > c ? b : (a > c ? c : a)) : (a > c ? a : (b > c ? c : b));
    } else {
        int a = r[in[0]], b = r[in[1]];
        used = a > b ? a : b;
        split = abs(a - b) > APART;
    }
}

int main(void) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    /* Unbuffered: a second command already sent must stay visible to select(). */
    setvbuf(stdin, NULL, _IONBF, 0);
    char line[40];
    for (;;) {
        fd_set fds;
        FD_ZERO(&fds);
        FD_SET(0, &fds);
        struct timeval tv = { 0, 300000 };
        if (select(1, &fds, NULL, NULL, &tv) > 0) {
            if (!fgets(line, sizeof line, stdin)) return 0;
            char x = 0;
            int n = 0;
            if (sscanf(line, "drift %c %d", &x, &n) == 2 && x >= 'a' && x <= 'c') {
                drift[x - 'a'] = n;
            } else if (sscanf(line, "pressure %d", &n) == 1) {
                pressure = n;
            } else if (sscanf(line, "return %c", &x) == 1 && x >= 'a' && x <= 'c') {
                int i = x - 'a';
                judge();
                if (!out[i]) continue;
                if (abs(r[i] - used) > APART) {
                    printf("{\"event\":\"refused: transmitter %c still reads %d.%d bar against %d.%d bar\"}\n", 'A' + i,
                           r[i] / 10, r[i] % 10, used / 10, used % 10);
                } else {
                    out[i] = 0;
                    away[i] = 0;
                    printf("{\"event\":\"transmitter %c returned to the vote\"}\n", 'A' + i);
                }
            } else if (strncmp(line, "reset", 5) == 0) {
                judge();
                if (feed) continue;
                if (split) {
                    printf("{\"event\":\"refused: the two transmitters left still disagree\"}\n");
                } else if (used >= HIGH) {
                    printf("{\"event\":\"refused: still %d.%d bar\"}\n", used / 10, used % 10);
                } else {
                    feed = 1;
                    printf("{\"event\":\"reset · feed open at %d.%d bar\"}\n", used / 10, used % 10);
                }
            }
            continue;
        }
        judge();
        if (!out[0] && !out[1] && !out[2]) {
            for (int i = 0; i < 3; i++) {
                away[i] = abs(r[i] - used) > APART ? away[i] + 1 : 0;
                if (away[i] >= REPORTS) {
                    out[i] = 1;
                    printf("{\"event\":\"transmitter %c voted out · it read %d.%d bar where the middle reading was %d.%d bar\"}\n",
                           'A' + i, r[i] / 10, r[i] % 10, used / 10, used % 10);
                    judge();
                    break;
                }
            }
        }
        if (feed && split) {
            feed = 0;
            printf("{\"event\":\"the two transmitters left disagree · no reading can be trusted · feed closed\"}\n");
        } else if (feed && used >= HIGH) {
            feed = 0;
            printf("{\"event\":\"%d.%d bar · high pressure · feed closed\"}\n", used / 10, used % 10);
        }
        printf("{\"r\":[%d,%d,%d],\"out\":[%d,%d,%d],\"used\":%d,\"split\":%d,\"feed\":%d}\n", r[0], r[1], r[2], out[0], out[1],
               out[2], used, split, feed);
    }
}
