/*
** EPITECH PROJECT, 2026
** video-code
** File description:
** ClipFrames
*/

#pragma once

#include <QCache>
#include <QString>
#include <QUrl>
#include <algorithm>
#include <cstddef>
#include <optional>

// -----------------------------------------------------------------------
// ClipFrames
//   What the timeline's thumbnails need that is neither decoding nor drawing,
//   kept apart so it is tested without a window, a decoder or a file (#190):
//   the address a strip writes for one picture, and where a decoded picture
//   is kept. ClipFrameProvider (ThumbProvider.hpp) does the rest.
// -----------------------------------------------------------------------
namespace VC::ClipFrames
{
    // One picture of a clip, as the strip asks for it:
    //
    //     image://clipframe/<film frame>/<the clip's playback, percent-encoded JSON>
    //
    // The playback is the Video's own `filepath`, `cuts`, `speedRamps`, `holds`
    // and `originFrame`, so the engine can say which frame of the file plays
    // at that film frame (PlaybackMap.hpp).
    struct Request
    {
        size_t  filmFrame{0};
        QString spec;
    };

    // Read back what Qt hands the provider.
    //
    // Qt decodes PART of the URL before the provider sees it (QUrl::PrettyDecoded:
    // spaces and accents yes, `%25`, `%23` and `%3F` no), so the rest is decoded
    // here. Decoding twice is safe for one reason: a literal `%` is the one thing
    // Qt never decodes, so every `%` left is the start of an escape.
    inline std::optional<Request> parseId(const QString& id)
    {
        const qsizetype slash = id.indexOf(QLatin1Char('/'));
        if (slash <= 0)
            return std::nullopt;

        bool             ok = false;
        const qulonglong frame = id.left(slash).toULongLong(&ok);
        if (!ok)
            return std::nullopt;

        const QString spec = QUrl::fromPercentEncoding(id.mid(slash + 1).toUtf8());
        if (spec.isEmpty())
            return std::nullopt;

        return Request{static_cast<size_t>(frame), spec};
    }

    // One decoded picture is one file AS IT WAS ON DISK (`stamp`: its size and
    // modification time), one frame of it, at one height. The frame is the
    // SOURCE frame, after cuts, ramps and holds: two film frames that play the
    // same image share a picture, and two clips cut from one file share theirs.
    inline QString cacheKey(const QString& path, const QString& stamp, size_t sourceFrame, int height)
    {
        return path + QLatin1Char('\n') + stamp + QLatin1Char('\n') + QString::number(sourceFrame) + QLatin1Char('@') + QString::number(height);
    }

    // Decoded pictures, least recently used out first, within a budget in KiB.
    //
    // A budget rather than a count: a picture's size follows the strip's height
    // and the video's proportions, and what has to stay bounded is memory. A
    // picture alone above the budget is not kept at all. Not thread-safe: the
    // provider holds its own lock around it.
    template <typename Picture>
    class FrameCache
    {
    public:

        explicit FrameCache(qsizetype budgetKiB)
            : _pictures(budgetKiB)
        {
        }

        bool insert(const QString& key, const Picture& picture, qsizetype costKiB)
        {
            return _pictures.insert(key, new Picture(picture), std::max<qsizetype>(costKiB, 1));
        }

        // Found, it becomes the most recently used.
        std::optional<Picture> find(const QString& key) const
        {
            const Picture* kept = _pictures.object(key);
            if (kept == nullptr)
                return std::nullopt;
            return *kept;
        }

        qsizetype usedKiB() const { return _pictures.totalCost(); }

    private:

        QCache<QString, Picture> _pictures;
    };
} // namespace VC::ClipFrames
