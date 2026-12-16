/*
** EPITECH PROJECT, 2026
** video-code
** File description:
** ThumbProvider
*/

#pragma once

#include <QHash>
#include <QImage>
#include <QMutex>
#include <QQuickImageProvider>
#include <QString>
#include <memory>

#include "window/ClipFrames.hpp"

namespace cv
{
    class VideoCapture;
}

namespace VC
{
    // -----------------------------------------------------------------------
    // ThumbProvider
    //   The bin's pictures: one small, cheap frame per file.
    //
    //   Deliberately tiny and deliberately rough.  A media browser that decodes
    //   full-resolution frames to draw them at ninety pixels spends a laptop's
    //   battery on pixels nobody can see — so the decode is asked for the size
    //   it will be drawn at, the frame is the FIRST one of a video (no seeking,
    //   which on a long file is the expensive part), and nothing is kept in
    //   memory beyond the QImage Qt's own pixmap cache holds.
    //
    //   Nothing else in the chrome touches the filesystem: a panel asks for
    //   "image://thumb/<path>" and gets a picture or nothing, and "nothing" is
    //   drawn as the coloured card that was there before thumbnails existed.
    // -----------------------------------------------------------------------
    class ThumbProvider : public QQuickImageProvider
    {
    public:

        ThumbProvider();
        ~ThumbProvider() override = default;

        QImage requestImage(const QString& id, QSize* size, const QSize& requestedSize) override;

    private:

        // decodeFirstFrame() — a video's opening frame, or a null image.
        static QImage decodeFirstFrame(const QString& path, int wanted);

        // decodeStill() — an image file, scaled down on the way in.
        static QImage decodeStill(const QString& path, int wanted);
    };

    // -----------------------------------------------------------------------
    // ClipFrameProvider
    //   The timeline's pictures: the frame a video clip plays at a moment of
    //   the film, for the strip drawn inside its bar (#190).
    //
    //   The strip names a film frame and hands over the clip's playback — file,
    //   cuts, speed ramps, holds, origin — and the engine's own PlaybackMap says
    //   which frame of the file that is. A thumbnail is therefore the image the
    //   render puts there, not the one at the same second of the file, and it
    //   is decoded the way Video decodes it: OpenCV, a seek to that frame. Then
    //   shrunk to the strip's height, which is the only size anyone sees.
    //
    //   Never on the UI thread: Qt calls this on its pixmap reader thread
    //   (ForceAsynchronousImageLoading, whatever the Image says). What is kept,
    //   and how much:
    //     - every picture, by file as it is on disk, source frame and height, in
    //       an LRU of a few MiB: a zoom that returns to a level, or a scroll
    //       back, asks for frames already decoded;
    //     - each file's frame count, so a picture already kept costs a stat and
    //       not an open;
    //     - ONE open decoder, the last file read. A strip asks for a dozen
    //       frames of one clip in a row; a decoder per file would hold every
    //       video's reference frames for as long as the editor stays open.
    // -----------------------------------------------------------------------
    class ClipFrameProvider : public QQuickImageProvider
    {
    public:

        ClipFrameProvider();
        ~ClipFrameProvider() override;

        QImage requestImage(const QString& id, QSize* size, const QSize& requestedSize) override;

    private:

        QImage picture(const QString& id, const QSize& requestedSize);

        // Both under `_lock`. `stamp` says which version of the file: one that
        // changed on disk is a new file, not a stale cache entry.
        size_t            frameCount(const QString& path, const QString& stamp);
        cv::VideoCapture* decoder(const QString& path, const QString& stamp);

        QMutex                            _lock;
        ClipFrames::FrameCache<QImage>    _pictures;
        QHash<QString, size_t>            _counts;
        QString                           _decoding;
        std::unique_ptr<cv::VideoCapture> _decoder;
    };
} // namespace VC
