/*
** EPITECH PROJECT, 2026
** video-code
** File description:
** ThumbProvider
*/

#include "window/ThumbProvider.hpp"

#include <QDateTime>
#include <QFileInfo>
#include <QMutexLocker>
#include <algorithm>
#include <nlohmann/json.hpp>
#include <opencv2/imgcodecs.hpp>
#include <opencv2/imgproc.hpp>
#include <opencv2/videoio.hpp>

#include "input/media/PlaybackMap.hpp"

namespace
{
    // Ninety-six pixels on the long edge. The cards are half that on a 2x
    // screen, and a thumbnail nobody can zoom has no reason to be sharper than
    // the screen it lands on.
    constexpr int kDefaultEdge = 96;

    // The strip's pictures are asked for at twice the 26 px a lane leaves them,
    // for a 2x screen; never taller than kTallest, whatever a caller asks.
    constexpr int kStripHeight = 52;
    constexpr int kTallest = 256;

    // 24 MiB of decoded pictures. A 16:9 frame at 52 px is 14 KiB: some 1700
    // of them, which is every slot of a long scene at several zoom levels.
    constexpr qsizetype kBudgetKiB = 24 * 1024;

    // A frame the decoder cannot read is retried this many frames earlier, as
    // Video::getFrameAt does all the way back to 0. A thumbnail gives up sooner:
    // the reader thread is shared with the bin's pictures.
    constexpr size_t kStepsBack = 8;

    // `scale` below 1 shrinks; nothing is ever enlarged.
    QImage toQImage(const cv::Mat& bgr, double scale)
    {
        if (bgr.empty())
            return {};

        cv::Mat small;
        if (scale < 1.0)
            // INTER_AREA is the cheap one for shrinking, and the only one that
            // does not turn a downscaled frame into aliased noise.
            cv::resize(bgr, small, cv::Size(), scale, scale, cv::INTER_AREA);
        else
            small = bgr;

        cv::Mat rgb;
        cv::cvtColor(small, rgb, cv::COLOR_BGR2RGB);

        // The QImage must own its pixels: `rgb` dies with this function.
        return QImage(rgb.data, rgb.cols, rgb.rows, static_cast<int>(rgb.step), QImage::Format_RGB888)
            .copy();
    }

    // The scale that brings the longest edge to `wanted` pixels.
    double toLongEdge(const cv::Mat& image, int wanted)
    {
        const int longest = std::max(image.cols, image.rows);
        return longest > 0 ? static_cast<double>(wanted) / longest : 1.0;
    }
} // namespace

VC::ThumbProvider::ThumbProvider()
    : QQuickImageProvider(QQuickImageProvider::Image)
{
}

QImage VC::ThumbProvider::decodeStill(const QString& path, int wanted)
{
    // IMREAD_REDUCED_COLOR_4 decodes at a QUARTER size, in the decoder, which is
    // most of the saving: a 6000-pixel photograph never becomes a 6000-pixel
    // buffer in the first place.
    cv::Mat image = cv::imread(path.toStdString(), cv::IMREAD_REDUCED_COLOR_4);
    if (image.empty())
        image = cv::imread(path.toStdString(), cv::IMREAD_COLOR);
    return toQImage(image, toLongEdge(image, wanted));
}

QImage VC::ThumbProvider::decodeFirstFrame(const QString& path, int wanted)
{
    cv::VideoCapture capture(path.toStdString());
    if (!capture.isOpened())
        return {};

    cv::Mat frame;
    capture >> frame;
    capture.release();
    return toQImage(frame, toLongEdge(frame, wanted));
}

QImage VC::ThumbProvider::requestImage(const QString& id, QSize* size, const QSize& requestedSize)
{
    const int wanted = requestedSize.width() > 0
                           ? std::max(requestedSize.width(), requestedSize.height())
                           : kDefaultEdge;

    const QString lowered = id.toLower();
    const bool    moving = lowered.endsWith(".mp4") || lowered.endsWith(".mov") || lowered.endsWith(".mkv") || lowered.endsWith(".webm") || lowered.endsWith(".avi");

    QImage picture = moving ? decodeFirstFrame(id, wanted) : decodeStill(id, wanted);

    // A file the decoders cannot read is not an error worth a warning: the panel
    // draws its coloured card instead, which is what it did before.
    if (size)
        *size = picture.size();
    return picture;
}

VC::ClipFrameProvider::ClipFrameProvider()
    : QQuickImageProvider(QQuickImageProvider::Image, QQmlImageProviderBase::ForceAsynchronousImageLoading), _pictures(kBudgetKiB)
{
}

// Out of line: the header only forward-declares cv::VideoCapture.
VC::ClipFrameProvider::~ClipFrameProvider() = default;

QImage VC::ClipFrameProvider::requestImage(const QString& id, QSize* size, const QSize& requestedSize)
{
    // Anything that cannot be answered — a file gone since the run, a frame the
    // decoder refuses — is no picture, and the clip's colour shows through.
    QImage answer = picture(id, requestedSize);
    if (size)
        *size = answer.size();
    return answer;
}

QImage VC::ClipFrameProvider::picture(const QString& id, const QSize& requestedSize)
{
    const auto request = ClipFrames::parseId(id);
    if (!request)
        return {};

    const nlohmann::json spec = nlohmann::json::parse(request->spec.toStdString(), nullptr, false);
    if (!spec.is_object() || !spec.contains("filepath") || !spec.at("filepath").is_string())
        return {};

    const QString   path = QString::fromStdString(spec.at("filepath").get<std::string>());
    const QFileInfo file(path);
    if (!file.isFile())
        return {};
    const QString stamp = QString::number(file.size()) + QLatin1Char(':') + QString::number(file.lastModified().toMSecsSinceEpoch());

    const int height = std::clamp(requestedSize.height() > 0 ? requestedSize.height() : kStripHeight, 8, kTallest);

    QMutexLocker hold(&_lock);

    const size_t frames = frameCount(path, stamp);
    if (frames == 0)
        return {};

    // The renderer's own answer to "which frame of the file plays here".
    size_t source = 0;
    try {
        source = PlaybackMap(spec.get<nlohmann::json::object_t>(), frames).sourceFrameAt(request->filmFrame);
    } catch (const nlohmann::json::exception&) {
        return {};
    }
    // Clamped as Video::getFrameAt clamps it: a clip cut down to nothing maps
    // past the file's last frame, and plays that last frame.
    source = std::min(source, frames - 1);

    const QString key = ClipFrames::cacheKey(path, stamp, source, height);
    if (auto kept = _pictures.find(key))
        return *kept;

    cv::VideoCapture* capture = decoder(path, stamp);
    if (capture == nullptr)
        return {};

    cv::Mat frame;
    for (size_t step = 0; step <= kStepsBack && step <= source && frame.empty(); step++) {
        capture->set(cv::CAP_PROP_POS_FRAMES, static_cast<double>(source - step));
        capture->read(frame);
    }
    if (frame.empty())
        return {};

    QImage shrunk = toQImage(frame, static_cast<double>(height) / frame.rows);
    if (!shrunk.isNull())
        _pictures.insert(key, shrunk, static_cast<qsizetype>(shrunk.sizeInBytes() / 1024));
    return shrunk;
}

size_t VC::ClipFrameProvider::frameCount(const QString& path, const QString& stamp)
{
    const QString file = path + QLatin1Char('\n') + stamp;
    const auto    known = _counts.constFind(file);
    if (known != _counts.constEnd())
        return known.value();

    cv::VideoCapture* capture = decoder(path, stamp);
    // Read the way Video's constructor reads it, so both count the same frames.
    // A stream that reports no count (-1) has none to show.
    const size_t frames = capture == nullptr ? 0 : static_cast<size_t>(std::max(0.0, capture->get(cv::CAP_PROP_FRAME_COUNT)));

    // A scene has a handful of video files. A table that only grew would hold
    // every version of every file the session ever saved; past that handful it
    // starts again.
    if (_counts.size() >= 64)
        _counts.clear();
    _counts.insert(file, frames);
    return frames;
}

cv::VideoCapture* VC::ClipFrameProvider::decoder(const QString& path, const QString& stamp)
{
    const QString file = path + QLatin1Char('\n') + stamp;
    if (_decoder && _decoding == file)
        return _decoder.get();

    // Closed before the next one opens: one decoder at a time, never two.
    _decoder.reset();
    _decoding.clear();

    auto capture = std::make_unique<cv::VideoCapture>(path.toStdString());
    if (!capture->isOpened())
        return nullptr;

    _decoder = std::move(capture);
    _decoding = file;
    return _decoder.get();
}
