import React, { useState, useRef, useEffect } from 'react';
import './ImageViewer.css';

function ImageViewer({ imageSrc, onClose }) {
  const [transform, setTransform] = useState({ x: 0, y: 0, scale: 1 });
  const imageRef = useRef(null);
  const isPanning = useRef(false);
  const lastMousePos = useRef({ x: 0, y: 0 });

  const handleMouseDown = (e) => {
    if (e.target === imageRef.current) {
      isPanning.current = true;
      lastMousePos.current = { x: e.clientX, y: e.clientY };
    }
  };

  const handleMouseMove = (e) => {
    if (isPanning.current) {
      const dx = e.clientX - lastMousePos.current.x;
      const dy = e.clientY - lastMousePos.current.y;
      setTransform(t => ({ ...t, x: t.x + dx, y: t.y + dy }));
      lastMousePos.current = { x: e.clientX, y: e.clientY };
    }
  };

  const handleMouseUp = () => {
    isPanning.current = false;
  };

  const handleWheel = (e) => {
    e.preventDefault();
    const scaleAmount = e.deltaY > 0 ? 0.9 : 1.1;
    const rect = imageRef.current.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;

    setTransform(t => {
      const newScale = Math.max(0.1, t.scale * scaleAmount);
      const newX = t.x - (mouseX - t.x) * (newScale / t.scale - 1);
      const newY = t.y - (mouseY - t.y) * (newScale / t.scale - 1);
      return { scale: newScale, x: newX, y: newY };
    });
  };
  
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [onClose]);


  if (!imageSrc) {
    return null;
  }

  return (
    <div className="image-viewer-modal" onMouseUp={handleMouseUp} onMouseLeave={handleMouseUp}>
      <button className="close-button" onClick={onClose}>&times;</button>
      <div 
        className="image-viewer-content"
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onWheel={handleWheel}
      >
        <img
          ref={imageRef}
          src={imageSrc}
          alt="Full view"
          style={{
            transform: `translate(${transform.x}px, ${transform.y}px) scale(${transform.scale})`,
            cursor: isPanning.current ? 'grabbing' : 'grab',
          }}
        />
      </div>
    </div>
  );
}

export default ImageViewer;
