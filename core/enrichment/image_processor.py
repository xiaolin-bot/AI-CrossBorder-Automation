"""
图片处理模块 - Pillow 批量处理

功能:
  - 批量下载商品图片
  - 缩放至统一尺寸
  - 添加水印
  - 格式转换 (WebP/JPEG)
  - 批量重命名
"""

import logging
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)


class ImageProcessor:
    """
    商品图片批量处理器
    """

    def __init__(self, output_dir: Optional[Path] = None):
        self.output_dir = output_dir or Path("data/processed/images")
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def resize_image(
        self,
        input_path: Path,
        output_path: Optional[Path] = None,
        max_size: tuple[int, int] = (800, 800),
        quality: int = 88,
        format: str = "JPEG",
    ) -> Path:
        """
        缩放单张图片

        Args:
            input_path: 输入图片路径
            output_path: 输出路径 (默认自动生成)
            max_size: 最大尺寸 (宽, 高)
            quality: JPEG 质量 1-100
            format: 输出格式

        Returns:
            输出文件路径
        """
        output_path = output_path or (
            self.output_dir / f"{input_path.stem}_resized.{format.lower()}"
        )

        img = Image.open(input_path).convert("RGB")
        img.thumbnail(max_size, Image.LANCZOS)
        img.save(output_path, format=format, quality=quality)

        logger.info(f"图片缩放完成: {input_path.name} → {output_path.name}")
        return output_path

    def add_watermark(
        self,
        input_path: Path,
        watermark_text: str = "© YourStore",
        output_path: Optional[Path] = None,
        position: tuple[int, int] = (10, 10),
        opacity: int = 80,
    ) -> Path:
        """
        添加文字水印

        Args:
            input_path: 输入图片路径
            watermark_text: 水印文字
            output_path: 输出路径
            position: 水印位置 (left, top)
            opacity: 透明度 0-255

        Returns:
            输出文件路径
        """
        output_path = output_path or (
            self.output_dir / f"{input_path.stem}_wm{input_path.suffix}"
        )

        img = Image.open(input_path).convert("RGBA")
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        try:
            font = ImageFont.truetype("arial.ttf", 24)
        except OSError:
            font = ImageFont.load_default()

        draw.text(position, watermark_text, fill=(255, 255, 255, opacity), font=font)

        watermarked = Image.alpha_composite(img, overlay)
        watermarked.convert("RGB").save(output_path, "JPEG", quality=92)

        logger.info(f"水印添加完成: {input_path.name}")
        return output_path

    def batch_process(
        self,
        image_paths: list[Path],
        resize: tuple[int, int] = (800, 800),
        watermark: Optional[str] = None,
        format: str = "JPEG",
    ) -> list[Path]:
        """
        批量处理图片 (缩放 + 可选水印)

        Args:
            image_paths: 输入图片路径列表
            resize: 缩放尺寸
            watermark: 水印文字 (None 则不添加)
            format: 输出格式

        Returns:
            输出文件路径列表
        """
        results = []
        for path in image_paths:
            if not path.exists():
                logger.warning(f"图片不存在: {path}")
                continue

            out = self.resize_image(path, max_size=resize, format=format)
            if watermark:
                out = self.add_watermark(out, watermark_text=watermark)
            results.append(out)

        logger.info(f"批量处理完成: {len(results)}/{len(image_paths)} 张")
        return results
