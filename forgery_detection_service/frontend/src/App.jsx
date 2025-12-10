import { useState, useEffect } from 'react';
import './App.css';
import ImageViewer from './ImageViewer';


function App() {
  const [serverUrl, setServerUrl] = useState('http://localhost:8000');
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [viewerImage, setViewerImage] = useState(null);


  useEffect(() => {
    // Load the default image
    const defaultImage = '/test_image.jpg';
    fetch(defaultImage)
      .then(res => res.blob())
      .then(blob => {
        const file = new File([blob], 'test_image.jpg', { type: 'image/jpeg' });
        setFile(file);
        setPreviewUrl(URL.createObjectURL(file));
      });
  }, []);

  const handleFileChange = (e) => {
    const selectedFile = e.target.files[0];
    if (selectedFile) {
      setFile(selectedFile);
      setPreviewUrl(URL.createObjectURL(selectedFile));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setResults([]);

    const formData = new FormData();
    formData.append('file', file);

    try {
      const response = await fetch(`${serverUrl}/detect`, {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      setResults(data);
    } catch (error) {
      console.error('Error detecting forgery:', error);
      setResults([{ error: error.message }]);
    } finally {
      setLoading(false);
    }
  };

  const openImageViewer = (imageSrc) => {
    setViewerImage(imageSrc);
  };

  const closeImageViewer = () => {
    setViewerImage(null);
  };

  const isVideo = file && file.type.startsWith('video/');

  return (
    <div className="App">
      <h1>Image and Video Forgery Detection</h1>
      <form onSubmit={handleSubmit}>
        <div>
          <label>Server URL:</label>
          <input
            type="text"
            value={serverUrl}
            onChange={(e) => setServerUrl(e.target.value)}
          />
        </div>
        <div>
          <label>Image/Video:</label>
          <input type="file" accept="image/*,video/*" onChange={handleFileChange} />
        </div>
        <button type="submit" disabled={loading || !file}>
          {loading ? 'Detecting...' : 'Detect Forgery'}
        </button>
      </form>

      <div className="results-container">
        <div className="image-preview">
          <h2>Preview</h2>
          {previewUrl && (
            isVideo ? (
              <video src={previewUrl} controls muted autoPlay loop playsInline />
            ) : (
              <img src={previewUrl} alt="Preview" onClick={() => openImageViewer(previewUrl)} />
            )
          )}
        </div>

        {results.length > 0 && (
          <div className="detection-results">
            <h2>Detection Results</h2>
            {results.map((result, index) => (
              <div key={index} className="detection-result-item">
                {result.error ? (
                  <p className="error">Error: {result.error}</p>
                ) : (
                  <>
                    {results.length > 1 && <h3>Frame {result.frame_index}</h3>}
                    <div className="summary-result">
                      <h3>Summary</h3>
                      <p>Verdict: <span className={result.summary.verdict}>{result.summary.verdict}</span></p>
                      <p>Score: {result.summary.score.toFixed(4)}</p>
                      <div className="result-images">
                        <div>
                          <h4>Combined Heatmap</h4>
                          <img
                            src={`data:image/png;base64,${result.summary.heatmap}`}
                            alt="Combined Heatmap"
                            onClick={() => openImageViewer(`data:image/png;base64,${result.summary.heatmap}`)}
                          />
                        </div>
                        <div>
                          <h4>Tampered Region</h4>
                          <img
                            src={`data:image/png;base64,${result.summary.tampered_region}`}
                            alt="Tampered Region"
                            onClick={() => openImageViewer(`data:image/png;base64,${result.summary.tampered_region}`)}
                          />
                        </div>
                      </div>
                    </div>
                    <div className="algorithm-results">
                      <h3>Algorithm Breakdown</h3>
                      {result.algorithms.map((algo, algoIndex) => (
                        <div key={algoIndex} className="algorithm-result">
                          <h4>{algo.name.toUpperCase()}</h4>
                          <p>Score: {algo.score.toFixed(4)}</p>
                          <img
                            src={`data:image/png;base64,${algo.heatmap}`}
                            alt={`${algo.name} Heatmap`}
                            onClick={() => openImageViewer(`data:image/png;base64,${algo.heatmap}`)}
                          />
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
      {viewerImage && <ImageViewer imageSrc={viewerImage} onClose={closeImageViewer} />}
    </div>
  );
}


export default App;
