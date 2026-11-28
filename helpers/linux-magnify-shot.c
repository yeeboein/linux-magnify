/*
 * linux-magnify-shot: capture one window through KWin's ScreenShot2 D-Bus API.
 *
 *   linux-magnify-shot <window-uuid> <output-file>
 *
 * Writes the raw pixels to <output-file> and prints "width height stride format"
 * (format is a QImage::Format number). KWin only answers programs whose .desktop
 * file lists X-KDE-DBUS-Restricted-Interfaces=org.kde.KWin.ScreenShot2, which is
 * why this is a separate, tiny executable: install.sh registers just this file,
 * not the Python interpreter.
 */
#include <errno.h>
#include <gio/gio.h>
#include <gio/gunixfdlist.h>
#include <stdio.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc != 3) {
        fprintf(stderr, "usage: %s <window-uuid> <output-file>\n", argv[0]);
        return 2;
    }
    GError *error = NULL;
    GDBusConnection *bus = g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, &error);
    if (!bus) {
        fprintf(stderr, "no session bus: %s\n", error->message);
        return 1;
    }
    int fds[2];
    if (pipe(fds) != 0) {
        perror("pipe");
        return 1;
    }
    GUnixFDList *fd_list = g_unix_fd_list_new();
    int handle = g_unix_fd_list_append(fd_list, fds[1], &error);
    close(fds[1]);
    if (handle < 0) {
        fprintf(stderr, "%s\n", error->message);
        return 1;
    }

    GVariantBuilder options;
    g_variant_builder_init(&options, G_VARIANT_TYPE("a{sv}"));
    g_variant_builder_add(&options, "{sv}", "include-decoration", g_variant_new_boolean(TRUE));
    g_variant_builder_add(&options, "{sv}", "include-cursor", g_variant_new_boolean(FALSE));
    g_variant_builder_add(&options, "{sv}", "native-resolution", g_variant_new_boolean(FALSE));

    /* KWin writes the pixels from a worker thread, so waiting for the reply first is safe. */
    GVariant *reply = g_dbus_connection_call_with_unix_fd_list_sync(
        bus, "org.kde.KWin.ScreenShot2", "/org/kde/KWin/ScreenShot2", "org.kde.KWin.ScreenShot2",
        "CaptureWindow", g_variant_new("(sa{sv}h)", argv[1], &options, handle),
        G_VARIANT_TYPE("(a{sv})"), G_DBUS_CALL_FLAGS_NONE, 4000, fd_list, NULL, NULL, &error);
    g_object_unref(fd_list);
    if (!reply) {
        close(fds[0]);
        fprintf(stderr, "CaptureWindow failed: %s\n", error->message);
        return 1;
    }

    GVariant *results = g_variant_get_child_value(reply, 0);
    guint32 width = 0, height = 0, stride = 0, format = 0;
    g_variant_lookup(results, "width", "u", &width);
    g_variant_lookup(results, "height", "u", &height);
    g_variant_lookup(results, "stride", "u", &stride);
    g_variant_lookup(results, "format", "u", &format);

    FILE *out = fopen(argv[2], "wb");
    if (!out) {
        perror("open output");
        close(fds[0]);
        return 1;
    }
    char buffer[65536];
    gsize total = 0, expected = (gsize)stride * height;
    while (total < expected) {
        ssize_t n = read(fds[0], buffer, sizeof buffer);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        fwrite(buffer, 1, (size_t)n, out);
        total += (gsize)n;
    }
    fclose(out);
    close(fds[0]);
    if (total < expected) {
        fprintf(stderr, "short read: %zu of %zu bytes\n", (size_t)total, (size_t)expected);
        return 1;
    }
    printf("%u %u %u %u\n", width, height, stride, format);
    return 0;
}
